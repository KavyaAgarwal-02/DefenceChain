# DefenceChain – Defence Spare Parts Traceability Using Blockchain

Academic Python prototype for tracking spare parts from manufacturer to defence depot. It demonstrates SHA-256 hash-linked blocks, Ed25519 digital signatures, role-based access, certificate generation/verification/revocation, custody transfers, security audit logs and tamper simulation.

## Run locally

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

## Demo accounts

| Username | Password |
|---|---|
| manufacturer | manufacturer123 |
| inspector | inspector123 |
| supplier | supplier123 |
| logistics | logistics123 |
| depot | depot123 |

## Tests

```bash
python -m unittest test_project -v
```

## Security and limitations

This is an educational single-node prototype, not an operational defence system. Demo passwords are public, private keys are stored locally without encryption, and audit logs are not independently tamper-proof. Use one session/process at a time and only synthetic data. Runtime ledger, keys, certificates and audit logs are generated locally and must not be committed. The tamper simulation changes memory only. See README.txt for original instructions.

## GitHub upload

See GITHUB_UPLOAD.md for browser and terminal instructions, including how `.gitignore` works.
