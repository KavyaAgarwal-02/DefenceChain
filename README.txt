DefenceChain Security Edition
Install: python -m pip install -r requirements.txt
Run: python -m streamlit run app.py
Tests: python -m unittest test_project.py -v
Demo credentials unchanged: role + 123.
New signed ledger starts empty; old blockchain_data.json is not modified or imported.
Keep signed_blockchain_data.json, signed_blockchain_data_keys.json and signed_blockchain_data_audit.jsonl together. Never share private keys.
Local educational keys are unencrypted and server-controlled; audit log is not tamper-proof. Use one session/process at a time. CLI accepts claimed roles, not authenticated identities. Use dashboard for login demo. Tamper test changes memory only.
