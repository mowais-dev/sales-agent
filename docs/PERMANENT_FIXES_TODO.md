# Permanent Fixes & Scale-Up Backlog

Items deferred until after active shift so running RDPs do not require an EXE rebuild/restart mid-shift:

1. **Fix `_delayed_callback()` transcript lookup & notes in [local_agent.py](file:///C:/laragon/www/python_app%20(1)/python_app/local_agent.py#L1680-L1705)**
   - Line 1682 currently scans `GLOBAL_STATE["transcripts"]` checking `if t.get("speaker") == "customer":`, while transcripts are recorded with `"speaker": "user"` (line 1559).
   - **Permanent fix**: Change check to `if t.get("speaker") in ("user", "customer"):` so `last_customer_text` and friend/family `referred_number` extraction work properly in Laravel `/callbacks` ingestion, and populate `notes` dynamically from the actual reason (e.g., hospital/medical, driving, busy) instead of hardcoded `"Customer requested callback: busy / driving"`.

2. **Sync offline fallback `extract_transfer_comment_local()` in [local_agent.py](file:///C:/laragon/www/python_app%20(1)/python_app/local_agent.py#L948-L1038)**
   - Mirror the server-side rules: device-only storage capacities (`64/128/256/512/1024 GB`, `1/2 TB`) without `150 GB` data false-positives, and always emit all 4 fields (`Mobile`, `Color`, `GB`, `Carrier`) using `"yet to confirm"` / `"yet to confirm (Default: <company_name>)"`.

3. **Rebuild & Repackage `SarahAgent.exe` + `/setup-files/SarahAgent_Complete_Setup.zip`**
   - After applying items 1–2, rebuild `SarahAgent.exe` with PyInstaller (`SarahAgent.spec`), deploy to existing RDPs via [deploy_fleet.ps1](file:///C:/laragon/www/python_app%20(1)/rdp_fleet/deploy_fleet.ps1), and refresh `/workspace/setup-files/SarahAgent_Complete_Setup.zip` on RunPod with the current `SarahAgent.exe`, `chrome_extension/`, `v8/`, and latest `config.json`.
