"""Educational single-node ledger. JSON persistence is optional for isolated tests."""
import hashlib
import json
import os
from functools import wraps
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization
from cryptography.exceptions import InvalidSignature
from pathlib import Path
from datetime import datetime, timezone

DATA = Path(__file__).with_name('signed_blockchain_data.json')
ROLES = ('manufacturer', 'inspector', 'supplier', 'logistics', 'depot')

def audited(fn):
    @wraps(fn)
    def wrapper(self, user, *args, **kwargs):
        try:
            result = fn(self, user, *args, **kwargs)
        except (ValueError, PermissionError, OSError) as exc:
            self.audit(user, fn.__name__, 'REJECTED', str(exc))
            raise
        self.audit(user, fn.__name__, 'SUCCESS', str(args[0]) if args else '')
        return result
    return wrapper

class DefenceBlockchain:
    def __init__(self, path=None):
        self.path = Path(path) if path else None
        self.chain, self.components, self.pending = [], {}, {}
        self.audit_rows = []
        self.audit_path = self.path.with_name(self.path.stem + '_audit.jsonl') if self.path else None
        self.key_path = self.path.with_name(self.path.stem + '_keys.json') if self.path else None
        if self.key_path and self.key_path.exists():
            raw = json.loads(self.key_path.read_text())
            self.keys = {r: Ed25519PrivateKey.from_private_bytes(bytes.fromhex(raw[r])) for r in ROLES}
        else:
            if self.path and self.path.exists():
                raise ValueError('Existing ledger has no signing keys. Back up legacy data and start a new signed ledger.')
            self.keys = {r: Ed25519PrivateKey.generate() for r in ROLES}
            if self.key_path:
                raw = {r:k.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption()).hex() for r,k in self.keys.items()}
                fd = os.open(self.key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, 'w') as out: json.dump(raw, out)
        if self.audit_path and self.audit_path.exists():
            self.audit_rows = [json.loads(line) for line in self.audit_path.read_text().splitlines() if line.strip()]
        if self.path and self.path.exists():
            self.chain = json.loads(self.path.read_text(encoding='utf-8'))
            self.require_valid()
            for block in self.chain[1:]:
                self.apply(block['transaction'])
        else:
            self.add_block({'action': 'GENESIS'})

    @staticmethod
    def hash_data(data):
        return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(',', ':')).encode()).hexdigest()

    def audit(self, actor, event, outcome, detail=''):
        row = dict(time=datetime.now(timezone.utc).isoformat(), actor=actor, event=event, outcome=outcome, detail=detail)
        if self.audit_path:
            with self.audit_path.open('a', encoding='utf-8') as out: out.write(json.dumps(row) + '\n')
        self.audit_rows.append(row)

    @staticmethod
    def signing_bytes(block):
        return json.dumps({k:v for k,v in block.items() if k not in ('hash','signature')}, sort_keys=True, separators=(',', ':')).encode()

    def expected_signer(self, tx):
        action = tx['action']
        if action == 'REGISTER': return 'manufacturer' if tx.get('actor') == 'manufacturer' else None
        if action in ('CERTIFY','REVOKE'): return 'inspector' if tx.get('actor') == 'inspector' else None
        if action == 'TRANSFER': return tx.get('from')
        if action == 'ACCEPT': return tx.get('to')
        return None

    def signature_valid(self, block):
        try:
            if block['index'] == 0: return block['transaction'] == {'action':'GENESIS'} and 'signature' not in block
            signer = self.expected_signer(block['transaction'])
            if signer != block['signer'] or signer not in self.keys: return False
            self.keys[signer].public_key().verify(bytes.fromhex(block['signature']), self.signing_bytes(block))
            return True
        except (InvalidSignature, ValueError, KeyError, TypeError): return False

    def block_checks(self, i):
        b = self.chain[i]
        return {'Hash': b['hash'] == self.hash_data({k:v for k,v in b.items() if k != 'hash'}),
                'Link': b['index'] == i and b['previous_hash'] == (self.chain[i-1]['hash'] if i else '0'),
                'Signature': self.signature_valid(b)}

    def validate_chain(self):
        try:
            return bool(self.chain) and self.chain[0]['transaction']['action'] == 'GENESIS' and all(
                b['index'] == i and b['previous_hash'] == (self.chain[i-1]['hash'] if i else '0')
                and self.signature_valid(b) and b['hash'] == self.hash_data({k:v for k,v in b.items() if k != 'hash'})
                for i,b in enumerate(self.chain))
        except (KeyError, TypeError, IndexError):
            return False

    def require_valid(self):
        if not self.validate_chain():
            raise ValueError('Blockchain integrity check failed.')

    def save(self):
        if self.path:
            tmp = self.path.with_suffix('.tmp')
            tmp.write_text(json.dumps(self.chain, indent=2), encoding='utf-8')
            os.replace(tmp, self.path)

    def add_block(self, tx):
        b = {'index':len(self.chain), 'time':datetime.now(timezone.utc).isoformat(), 'transaction':tx,
             'previous_hash':self.chain[-1]['hash'] if self.chain else '0'}
        if tx['action'] != 'GENESIS':
            b['signer'] = self.expected_signer(tx)
            b['signature'] = self.keys[b['signer']].sign(self.signing_bytes(b)).hex()
        b['hash'] = self.hash_data(b)
        self.chain.append(b)
        try:
            self.save()
        except OSError:
            self.chain.pop()
            raise
        self.apply(tx)

    def apply(self, tx):
        a = tx['action']
        if a == 'GENESIS': return
        cid = tx['component_id']
        if a == 'REGISTER':
            self.components[cid] = dict(name=tx['name'], batch=tx['batch'], serial=tx['serial'], manufactured=tx['manufactured'], holder='manufacturer', certified=False, certificate_hash=None, status='NOT CERTIFIED')
        elif a == 'CERTIFY':
            self.components[cid].update(certified=True, certificate_hash=tx['certificate_hash'], status='VALID')
        elif a == 'REVOKE':
            self.components[cid].update(certified=False, status='REVOKED')
            self.pending.pop(cid, None)
        elif a == 'TRANSFER': self.pending[cid] = tx['to']
        elif a == 'ACCEPT':
            self.components[cid]['holder'] = tx['to']
            self.pending.pop(cid, None)

    def get_component(self, cid):
        if cid not in self.components: raise ValueError('Unknown component ID.')
        return self.components[cid]

    @audited
    def register(self, user, cid, name, batch='', serial='', manufactured=''):
        self.require_valid()
        if user != 'manufacturer': raise PermissionError('Only manufacturer can register.')
        if not cid.strip() or not name.strip(): raise ValueError('ID and name required.')
        if cid in self.components: raise ValueError('Duplicate component ID.')
        self.add_block(dict(action='REGISTER', component_id=cid, name=name, batch=batch, serial=serial, manufactured=manufactured, actor=user))

    @staticmethod
    def file_hash(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()

    @audited
    def certify(self, user, cid, path):
        self.require_valid()
        if user != 'inspector': raise PermissionError('Only inspector can certify.')
        if self.get_component(cid)['certified']: raise ValueError('Already certified.')
        digest = self.file_hash(path)
        self.add_block(dict(action='CERTIFY', component_id=cid, actor=user, certificate_hash=digest))
        return digest

    def verify_certificate(self, cid, path):
        self.require_valid()
        c = self.get_component(cid)
        return c['certified'] and self.file_hash(path) == c['certificate_hash']

    @audited
    def revoke(self, user, cid, reason='Inspection failed'):
        self.require_valid()
        if user != 'inspector': raise PermissionError('Only inspector can revoke.')
        if not self.get_component(cid)['certified']: raise ValueError('No valid certificate.')
        self.add_block(dict(action='REVOKE', component_id=cid, actor=user, reason=reason))

    @audited
    def transfer(self, user, cid, receiver):
        self.require_valid()
        c = self.get_component(cid)
        if c['holder'] != user: raise PermissionError('Only current holder can transfer.')
        route = {'manufacturer':'supplier','supplier':'logistics','logistics':'depot'}
        if route.get(user) != receiver or receiver is None: raise ValueError('Invalid next stakeholder.')
        if not c['certified']: raise ValueError('Valid certificate required.')
        if cid in self.pending: raise ValueError('Transfer already pending.')
        self.add_block(dict(action='TRANSFER', component_id=cid, **{'from':user,'to':receiver}))

    @audited
    def accept(self, user, cid):
        self.require_valid()
        c = self.get_component(cid)
        if self.pending.get(cid) != user: raise PermissionError('Only designated receiver can accept.')
        if not c['certified']: raise ValueError('Valid certificate required.')
        self.add_block(dict(action='ACCEPT', component_id=cid, **{'from':c['holder'],'to':user}))

    def history(self, cid):
        self.require_valid(); self.get_component(cid)
        return [b for b in self.chain if b['transaction'].get('component_id') == cid]

    initiate_transfer = transfer
    accept_transfer = accept


def main():
    s = DefenceBlockchain(DATA)
    while True:
        print('\n1 Register | 2 Certify | 3 Verify | 4 Transfer | 5 Accept | 6 Track | 7 Validate | 8 Blocks | 9 Revoke | 0 Exit')
        choice = input('Choice: ')
        try:
            if choice == '0': break
            if choice == '1': s.register(input('User: '),input('ID: '),input('Name: '),input('Batch: '),input('Serial: '),input('Manufacturing date: '))
            elif choice == '2': print(s.certify(input('User: '),input('ID: '),input('Certificate path: ')))
            elif choice == '3': print('VALID' if s.verify_certificate(input('ID: '),input('Certificate path: ')) else 'INVALID')
            elif choice == '4': s.transfer(input('User: '),input('ID: '),input('Receiver: '))
            elif choice == '5': s.accept(input('User: '),input('ID: '))
            elif choice == '6': print(json.dumps(s.history(input('ID: ')),indent=2))
            elif choice == '7': print('VALID' if s.validate_chain() else 'INVALID')
            elif choice == '8': print(json.dumps(s.chain,indent=2))
            elif choice == '9': s.revoke(input('User: '),input('ID: '),input('Reason: '))
            else: print('Invalid choice')
        except (ValueError, PermissionError, OSError) as e: print('ERROR:',e)

if __name__ == '__main__': main()
