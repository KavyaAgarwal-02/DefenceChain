"""Streamlit dashboard for the Defence Spare Parts blockchain prototype.

Place this file in the same folder as main.py, then run:
    streamlit run app.py
"""
import copy
import json
from pathlib import Path
from datetime import date
import os
import sys
import tempfile

import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from main import DefenceBlockchain, DATA  # noqa: E402

st.set_page_config(page_title="Defence Parts Ledger", page_icon="🔗", layout="wide")

# ---------------------------------------------------------------- state
if "system" not in st.session_state:
    try:
        st.session_state.system = DefenceBlockchain(DATA)
    except (ValueError, OSError, KeyError) as err:
        st.error(f"Ledger startup blocked: {err}")
        st.stop()
    st.session_state.backup_chain = None
    st.session_state.flash = None

system: DefenceBlockchain = st.session_state.system

ROLE_LABELS = {
    "manufacturer": "Manufacturer",
    "inspector": "Inspector",
    "supplier": "Supplier",
    "logistics": "Logistics",
    "depot": "Depot",
}
ERRORS = (ValueError, PermissionError, KeyError, OSError)


def attempt(action, success_message):
    """Run a ledger action. Show the error, or confirm and refresh the page."""
    try:
        action()
    except KeyError as err:
        st.error(f"Unknown component ID: {err}")
    except ERRORS as err:
        st.error(str(err))
    else:
        st.session_state.flash = success_message
        st.rerun()


def with_temp_file(uploaded):
    """The ledger hashes files by path, so save the upload to a temp file."""
    handle = tempfile.NamedTemporaryFile(delete=False)
    handle.write(uploaded.getvalue())
    handle.close()
    return handle.name


def show_table(rows):
    """Render a list of dicts as a markdown table (no pandas or numpy needed)."""
    if not rows:
        st.caption("Nothing to show yet.")
        return
    headers = list(rows[0].keys())

    def cell(value):
        return str(value).replace("|", "/").replace("\n", " ")

    lines = [
        "| " + " | ".join(headers) + " |",
        "|" + "|".join(" --- " for _ in headers) + "|",
    ]
    for row in rows:
        lines.append("| " + " | ".join(cell(row[h]) for h in headers) + " |")
    st.markdown("\n".join(lines))


def component_ids():
    return list(system.components.keys())


def history_rows(component_id):
    rows = []
    for block in system.chain:
        tx = block["transaction"]
        if tx.get("component_id") == component_id:
            detail = {k: v for k, v in tx.items() if k not in ("action", "component_id")}
            rows.append({
                "Block": block["index"],
                "Time": block["time"][:19],
                "Action": tx["action"],
                "Details": ", ".join(f"{k}: {v}" for k, v in detail.items()),
            })
    return rows


# -------------------------------------------------------------- sidebar
with st.sidebar:
    st.header("Acting as")
    if "actor" not in st.session_state:
        username = st.selectbox("Username", list(ROLE_LABELS))
        password = st.text_input("Password", type="password")
        st.caption("Demo password: role name followed by 123, e.g. inspector123")
        if st.button("Login"):
            if password == username + "123":
                system.audit(username, "LOGIN", "SUCCESS")
                st.session_state.actor = username
                st.rerun()
            else:
                system.audit(username, "LOGIN", "REJECTED", "Incorrect password")
                st.error("Incorrect password")
        st.stop()
    actor = st.session_state.actor
    st.write(ROLE_LABELS[actor])
    if st.button("Logout"):
        system.audit(actor, "LOGOUT", "SUCCESS")
        del st.session_state.actor
        st.rerun()
    st.caption("Educational login only. Use one dashboard session at a time.")

# --------------------------------------------------------------- header
valid = system.validate_chain()

st.title("DefenceChain | Spare Parts Ledger")
st.caption("Fictional parts only. Successful ledger mutations add blocks. Verification is read-only.")

if st.session_state.flash:
    st.success(st.session_state.flash)
    st.session_state.flash = None

if valid:
    st.success("Ledger is valid. All block hashes and links match.")
else:
    st.error("Tampering detected. Every action is blocked until the ledger is restored.")

pending_count = len(system.pending)
certified_count = sum(c["certified"] for c in system.components.values())
m1, m2, m3, m4 = st.columns(4)
m1.metric("Blocks", len(system.chain))
m2.metric("Components", len(system.components))
m3.metric("Certified", certified_count)
m4.metric("Awaiting acceptance", pending_count)

tabs = st.tabs([
    "Components", "Register", "Certify and verify",
    "Transfer", "Track", "Ledger and tamper test", "Blockchain Visualisation", "Reports and tests", "Security audit",
])

# ----------------------------------------------------------- components
with tabs[0]:
    if not system.components:
        st.info("No components yet. Switch to Manufacturer and use the Register tab.")
    else:
        search = st.text_input("Search ID or name").lower()
        holder_filter = st.selectbox("Holder", ["All"] + list(ROLE_LABELS))
        status_filter = st.selectbox("Certificate status", ["All", "VALID", "NOT CERTIFIED", "REVOKED"])
        show_table([
            {
                "Component ID": cid,
                "Name": comp["name"],
                "Held by": ROLE_LABELS.get(comp["holder"], comp["holder"]),
                "Certified": comp["status"],
                "Batch": comp["batch"], "Serial": comp["serial"], "Manufactured": comp["manufactured"],
                "Incoming to": ROLE_LABELS.get(system.pending.get(cid), "") if cid in system.pending else "",
                "Certificate hash": (comp["certificate_hash"] or "")[:16],
            }
            for cid, comp in system.components.items()
            if search in (cid + " " + comp["name"]).lower() and (holder_filter == "All" or comp["holder"] == holder_filter) and (status_filter == "All" or comp["status"] == status_filter)
        ])

# ------------------------------------------------------------- register
with tabs[1]:
    st.subheader("Register a component")
    st.caption("Only the manufacturer can register. Component IDs must be unique.")
    with st.form("register_form", clear_on_submit=True):
        new_id = st.text_input("Component ID", placeholder="COMP001")
        new_name = st.text_input("Component name", placeholder="Aircraft Valve")
        batch = st.text_input("Batch number")
        serial = st.text_input("Serial number")
        manufactured = st.date_input("Manufacturing date", max_value=date.today())
        submitted = st.form_submit_button("Register component")
    if submitted:
        if not new_id.strip() or not new_name.strip():
            st.error("Enter both a component ID and a name.")
        else:
            attempt(
                lambda: system.register(actor, new_id.strip(), new_name.strip(), batch, serial, str(manufactured)),
                f"Registered {new_id.strip()}.",
            )

# ------------------------------------------------------ certify / verify
with tabs[2]:
    left, right = st.columns(2)
    with left:
        st.subheader("Certify")
        st.caption("Only the inspector can certify. The file's SHA-256 hash goes on the ledger, not the file.")
        if not system.components:
            st.info("Register a component first.")
        else:
            cert_id = st.selectbox("Component", component_ids(), key="cert_id")
            cert_file = st.file_uploader("Certificate file", key="cert_file")
            if st.button("Certify component"):
                if cert_file is None:
                    st.error("Upload a certificate file first.")
                else:
                    path = with_temp_file(cert_file)
                    try:
                        attempt(
                            lambda: system.certify(actor, cert_id, path),
                            f"Certified {cert_id}.",
                        )
                    finally:
                        os.remove(path)
    with right:
        st.subheader("Verify")
        st.caption("Upload a file to check it against the hash stored on the ledger.")
        if not system.components:
            st.info("Register a component first.")
        else:
            ver_id = st.selectbox("Component", component_ids(), key="ver_id")
            ver_file = st.file_uploader("File to check", key="ver_file")
            if st.button("Verify certificate"):
                if ver_file is None:
                    st.error("Upload a file to check.")
                else:
                    path = with_temp_file(ver_file)
                    try:
                        ok = system.verify_certificate(ver_id, path)
                        system.audit(actor, "VERIFY_CERTIFICATE", "SUCCESS" if ok else "REJECTED", ver_id)
                        if ok:
                            st.success("Valid. The file matches the certified hash.")
                        else:
                            st.error("Invalid. The file differs from the certified version, or the part is not certified.")
                    except ERRORS as err:
                        st.error(str(err))
                    finally:
                        os.remove(path)

    st.divider()
    st.subheader("Generate or revoke a simulated certificate")
    if system.components:
        cid = st.selectbox("Component for inspection", component_ids(), key="generate_id")
        notes = st.text_input("Inspection notes", "Quality inspection passed")
        if st.button("Generate and certify", disabled=actor != "inspector"):
            import uuid
            folder = Path(__file__).with_name("certificates")
            try:
                folder.mkdir(exist_ok=True)
                path = folder / (uuid.uuid4().hex + ".txt")
                path.write_text(f"SIMULATED QUALITY CERTIFICATE\nComponent: {cid}\nName: {system.components[cid]['name']}\nInspector: {actor}\nDate: {date.today()}\nResult: PASS\nNotes: {notes}\n", encoding="utf-8")
                try: system.certify(actor, cid, path)
                except Exception:
                    path.unlink(missing_ok=True)
                    raise
                st.session_state.generated = str(path)
                st.rerun()
            except ERRORS as err: st.error(str(err))
        if st.session_state.get("generated") and Path(st.session_state.generated).exists():
            st.download_button("Download generated certificate", Path(st.session_state.generated).read_bytes(), file_name="quality_certificate.txt")
        reason = st.text_input("Revocation reason", "Defect found")
        if st.button("Revoke certificate", disabled=actor != "inspector"):
            attempt(lambda: system.revoke(actor, cid, reason), "Certificate revoked; pending transfer cancelled.")

# ------------------------------------------------------------- transfer
with tabs[3]:
    left, right = st.columns(2)
    with left:
        st.subheader("Start a transfer")
        st.caption("The current holder names a receiver. Custody does not change yet.")
        if not system.components:
            st.info("Register a component first.")
        else:
            tr_id = st.selectbox("Component", component_ids(), key="tr_id")
            receivers = [r for r in ROLE_LABELS if r != actor]
            tr_to = st.selectbox("Send to", receivers, format_func=ROLE_LABELS.get)
            if st.button("Start transfer"):
                attempt(
                    lambda: system.transfer(actor, tr_id, tr_to),
                    f"Transfer of {tr_id} to {ROLE_LABELS[tr_to]} started.",
                )
    with right:
        st.subheader("Accept a transfer")
        st.caption(f"Transfers waiting for {ROLE_LABELS[actor]}.")
        mine = [cid for cid, to in system.pending.items() if to == actor]
        if not mine:
            st.info("Nothing is waiting for this role.")
        else:
            acc_id = st.selectbox("Component", mine, key="acc_id")
            if st.button("Accept transfer"):
                attempt(
                    lambda: system.accept(actor, acc_id),
                    f"{ROLE_LABELS[actor]} accepted {acc_id}.",
                )

# ---------------------------------------------------------------- track
with tabs[4]:
    st.subheader("Track a component")
    if not system.components:
        st.info("No components to track yet.")
    else:
        trk_id = st.selectbox("Component", component_ids(), key="trk_id")
        comp = system.components[trk_id]
        a, b, c = st.columns(3)
        a.metric("Current holder", ROLE_LABELS.get(comp["holder"], comp["holder"]))
        b.metric("Certified", "Yes" if comp["certified"] else "No")
        c.metric("Waiting for", ROLE_LABELS.get(system.pending.get(trk_id), "Nobody"))
        if valid:
            route = ["manufacturer", "supplier", "logistics", "depot"]
            st.progress((route.index(comp["holder"])+1)/4)
            st.write(" → ".join(ROLE_LABELS[r] + (" (current)" if r == comp["holder"] else "") for r in route))
            show_table(history_rows(trk_id))
        else:
            st.error("History is hidden because the ledger failed validation.")

# --------------------------------------------------------------- ledger
with tabs[5]:
    st.subheader("Ledger")
    show_table([
        {
            "Block": b["index"],
            "Action": b["transaction"].get("action"),
            "Component": b["transaction"].get("component_id", ""),
            "Previous hash": b["previous_hash"][:12],
            "Hash": b["hash"][:12],
        }
        for b in system.chain
    ])

    with st.expander("Raw blocks"):
        for block in system.chain:
            st.json(block, expanded=False)

    st.subheader("Tamper test")
    st.caption(
        "Edit a block directly, bypassing the rules, to see validation catch it. "
        "A backup is kept so you can restore the ledger afterwards."
    )
    t1, t2, t3 = st.columns([2, 1, 1])
    target = t1.selectbox(
        "Block to tamper with",
        [b["index"] for b in system.chain],
        disabled=not valid,
    )
    if t2.button("Tamper with block", disabled=not valid, width="stretch"):
        st.session_state.backup_chain = copy.deepcopy(system.chain)
        system.chain[target]["transaction"]["tampered"] = "yes"
        system.audit(actor, "SIMULATED_TAMPER", "DETECTED", f"Block {target}")
        st.session_state.flash = f"Block {target} was edited directly."
        st.rerun()
    if t3.button(
        "Restore ledger",
        disabled=st.session_state.backup_chain is None,
        width="stretch",
    ):
        system.chain[:] = st.session_state.backup_chain
        st.session_state.backup_chain = None
        system.audit(actor, "RESTORE", "SUCCESS", "In-memory demo restored")
        st.session_state.flash = "Ledger restored from backup."
        st.rerun()


# ------------------------------------------------ graphical blockchain
with tabs[6]:
    st.subheader("Blockchain Visualisation")
    st.caption("Each block points to the previous block through its SHA-256 hash. New transactions appear automatically.")
    if valid:
        st.success("Blockchain is valid: all block hashes and links match.")
    else:
        st.error("Blockchain validation failed. Restore the ledger in the tamper test tab.")

    for position, block in enumerate(system.chain):
        tx = block["transaction"]
        if position:
            st.markdown("<div style='text-align:center;font-size:28px'>↓</div>", unsafe_allow_html=True)
            linked = block["previous_hash"] == system.chain[position - 1]["hash"]
            if linked:
                st.caption("Hash link matches the previous block.")
            else:
                st.error("Broken link to the previous block.")
        with st.container(border=True):
            st.markdown(f"### Block {block['index']} — {tx.get('action', 'Unknown')}")
            st.caption(f"Timestamp: {block['time']}")
            if tx.get("component_id"):
                st.text(f"Component: {tx['component_id']}")
            for key, value in tx.items():
                if key not in ("action", "component_id"):
                    st.text(f"{key}: {value}")
            st.write("Signer:", block.get("signer", "Genesis (unsigned)"))
            st.write("Signature check:", "PASS" if system.signature_valid(block) else "FAIL")
            st.markdown("**Previous hash**")
            st.code(str(block["previous_hash"]), language=None)
            st.markdown("**Current hash**")
            st.code(str(block["hash"]), language=None)
            with st.expander("Full block data"):
                st.json(block)

with tabs[7]:
    st.subheader("Export and evaluation")
    st.download_button("Download blockchain JSON", json.dumps(system.chain, indent=2), "blockchain_report.json", "application/json")
    if valid and system.components:
        report_id = st.selectbox("Component report", component_ids(), key="report_id")
        st.download_button("Download component history", json.dumps(system.history(report_id), indent=2), "component_history.json", "application/json")
    st.bar_chart({"Certified": [certified_count], "Not certified": [len(system.components)-certified_count]})
    if st.button("Run automated tests (isolated ledger)"):
        import subprocess
        result = subprocess.run([sys.executable, "-m", "unittest", "test_project.py", "-v"], cwd=os.path.dirname(__file__), capture_output=True, text=True)
        st.code(result.stdout + result.stderr)
        if result.returncode == 0: st.success("All tests passed")
        else: st.error("Tests failed")

with tabs[8]:
    st.subheader("Digital signature verification")
    st.caption("Ed25519 signatures cover block contents and previous hash. Genesis is unsigned by design.")
    show_table([{"Block": i, "Signer": b.get("signer", "Genesis"), **{k: "PASS" if v else "FAIL" for k,v in system.block_checks(i).items()}} for i,b in enumerate(system.chain)])
    st.subheader("Security audit history")
    st.caption("Local demonstration log, not an independently protected forensic record. The simulated tamper actor is known only because the app initiated the test.")
    outcome = st.selectbox("Filter outcome", ["All", "SUCCESS", "REJECTED", "DETECTED"])
    show_table([r for r in reversed(system.audit_rows) if outcome == "All" or r["outcome"] == outcome])
    st.download_button("Download audit log", json.dumps(system.audit_rows, indent=2), "security_audit.json", "application/json")
