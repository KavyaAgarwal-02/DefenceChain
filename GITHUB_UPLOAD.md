# Upload DefenceChain to GitHub (Windows / VS Code)

## Option 1: Browser (easiest)
1. Extract the ZIP into a new folder. Do not upload the ZIP itself.
2. Sign in at https://github.com/new and create a repository named DefenceChain. Choose Private if assignment publication is restricted. Do not initialize a README, license or gitignore: these files are already supplied where applicable.
3. Use the empty repository's “uploading an existing file” link (or Add file > Upload files).
4. Upload the eight extracted files, including `.gitignore`. Do not upload any generated ledger, key, certificate or audit files. If the browser hides `.gitignore`, create it on GitHub using Add file > Create new file and copy the supplied contents from VS Code.
5. Commit with message “Initial DefenceChain project”.

## Option 2: Git terminal
Install Git from https://git-scm.com/downloads if needed. Open the extracted folder in VS Code, then Terminal > New Terminal. Create an empty GitHub repository as above. Run:

```powershell
git init
git add .
git status
```

Review the staged files: only source and documentation should appear. Then run:

```powershell
git commit -m "Initial DefenceChain project"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/DefenceChain.git
git push -u origin main
```

Replace YOUR_USERNAME. If Git asks for identity, configure `git config --global user.name "Your Name"` and `git config --global user.email "Your Email"` and retry the commit.

## How to run .gitignore
You do not execute it. Git automatically reads it from the repository root. To verify it after `git init`, run:

```powershell
git check-ignore -v signed_blockchain_data_keys.json
```

It should print the matching ignore rule. `git status --ignored` shows ignored files that exist locally. Browser uploads do NOT enforce .gitignore. Already tracked files are not automatically untracked; never publish private keys. If keys were already published, treat them as compromised and rotate them.

## Run the project
```powershell
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Login as manufacturer with manufacturer123 (demo only). GitHub hosts source code, not the running dashboard.
