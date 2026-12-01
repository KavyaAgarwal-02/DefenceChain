import tempfile
import unittest
from pathlib import Path
from main import DefenceBlockchain

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.file = Path(self.tmp.name)/'cert.txt'; self.file.write_text('PASS')
        self.s = DefenceBlockchain(); self.s.register('manufacturer','C1','Valve')
    def certify(self): self.s.certify('inspector','C1',self.file)
    def test_registration(self): self.assertEqual(self.s.components['C1']['holder'],'manufacturer')
    def test_duplicate(self):
        with self.assertRaises(ValueError): self.s.register('manufacturer','C1','Valve')
    def test_role(self):
        with self.assertRaises(PermissionError): self.s.register('supplier','C2','Valve')
    def test_certificate(self):
        self.certify(); self.assertTrue(self.s.verify_certificate('C1',self.file))
    def test_modified_certificate(self):
        self.certify(); self.file.write_text('changed'); self.assertFalse(self.s.verify_certificate('C1',self.file))
    def test_route(self):
        self.certify()
        for a,b in [('manufacturer','supplier'),('supplier','logistics'),('logistics','depot')]: self.s.transfer(a,'C1',b); self.s.accept(b,'C1')
        self.assertEqual(self.s.components['C1']['holder'],'depot'); self.assertEqual(len(self.s.chain),9)
    def test_unauthorised_transfer(self):
        self.certify()
        with self.assertRaises(PermissionError): self.s.transfer('supplier','C1','logistics')
    def test_tampering(self):
        self.s.chain[1]['transaction']['name']='Fake'; self.assertFalse(self.s.validate_chain())
        with self.assertRaises(ValueError): self.certify()
    def test_revocation(self):
        self.certify(); self.s.transfer('manufacturer','C1','supplier'); self.s.revoke('inspector','C1')
        self.assertFalse(self.s.verify_certificate('C1',self.file)); self.assertNotIn('C1',self.s.pending)
    def test_persistence(self):
        p=Path(self.tmp.name)/'ledger.json'; s=DefenceBlockchain(p); s.register('manufacturer','C2','Sensor'); s.certify('inspector','C2',self.file); s.transfer('manufacturer','C2','supplier')
        loaded=DefenceBlockchain(p); self.assertEqual(loaded.chain,s.chain); self.assertEqual(loaded.components,s.components); self.assertEqual(loaded.pending,s.pending)
    def test_wrong_receiver(self):
        self.certify(); self.s.transfer('manufacturer','C1','supplier')
        with self.assertRaises(PermissionError): self.s.accept('depot','C1')
    def test_uncertified_transfer(self):
        with self.assertRaises(ValueError): self.s.transfer('manufacturer','C1','supplier')
    def test_signature(self):
        self.assertTrue(self.s.signature_valid(self.s.chain[1]))
        self.s.chain[1]['transaction']['name'] = 'Forged'
        b = self.s.chain[1]
        b['hash'] = self.s.hash_data({k:v for k,v in b.items() if k != 'hash'})
        self.assertFalse(self.s.signature_valid(b))
        self.assertFalse(self.s.validate_chain())
    def test_audit_rejection(self):
        with self.assertRaises(PermissionError): self.s.register('supplier','C2','Valve')
        self.assertEqual(self.s.audit_rows[-1]['outcome'], 'REJECTED')
    def test_audit_persistence(self):
        p = Path(self.tmp.name)/'signed.json'
        s = DefenceBlockchain(p); s.register('manufacturer','C2','Valve')
        loaded = DefenceBlockchain(p)
        self.assertEqual(loaded.audit_rows[-1]['actor'], 'manufacturer')
        self.assertTrue(loaded.signature_valid(loaded.chain[1]))
if __name__=='__main__': unittest.main()
