# Install & test on Issabel 5.5

Requirements: Issabel 5.5 (Asterisk 18), Python 3.6+ (already there), outbound HTTPS from the
server to `api.gapgpt.ir` and `api2.novincn.ir`, and `ffmpeg` or `sox` (the installer adds `sox` if
neither is present).

## 1. Install
```bash
git clone https://github.com/noviincn-create/issabel-hubspot-iv
cd issabel-hubspot-iv
sudo ./install.sh
```
Safe to re-run: it never overwrites `config.ini` or an installed Dialplan block.

## 2. Configure
```bash
sudo nano /etc/issabel-hubspot-ivr/config.ini      # replace every CHANGE_ME
sudo -u asterisk python3 /opt/issabel-hubspot-ivr/tools/list_pipelines.py
```
`list_pipelines.py` prints the `pipeline` and `dealstage` ids to copy into the config.
The config holds your API keys: keep it `chmod 600` (the installer does this) and never commit it.

## 3. Generate the spoken prompts (once)
```bash
sudo -u asterisk python3 /opt/issabel-hubspot-ivr/tools/make_prompts.py
```
This creates the menu, welcome, wait, unclear, transfer and digit prompts in
`/var/lib/asterisk/sounds/custom/ivr/`. Re-run it after changing any text in `ivr/prompts.py`.

## 4. Connect a number to the IVR
In the Issabel/FreePBX admin:
1. **Admin → Custom Destinations → Add**: Target `ivr-hubspot-order,s,1`, description "HubSpot order IVR".
2. **Inbound Routes**: set the destination of your number to that Custom Destination.

## 5. Test-call checklist
Run `tail -f /var/log/issabel-hubspot-ivr.log` in another terminal, then call and check:

| # | Action | Expected |
|---|--------|----------|
| 1 | Call in | Menu plays: 1 = order, 0 = operator |
| 2 | Press 0 | "Transferring" prompt, extension 101 rings |
| 3 | Press 1, wait for the beep, say an order, press `#` | "Please wait" + hold music |
| 4 | After a few seconds | Title and tracking code read out, then repeated; call ends |
| 5 | Open HubSpot | New Deal with the title; the tracking code is in its description |
| 6 | Call, press 1, say nothing / mumble | "Please explain again" once, then transfer to 101; **no** Deal created |
| 7 | Hang up mid-recording | Log says "caller hung up"; no Deal, no error |
| 8 | Temporarily break the HubSpot token, place an order | Caller goes to the operator; recording kept in `/var/lib/issabel-hubspot-ivr/failed/` |

## Troubleshooting
- **Silence after the menu / call drops:** a prompt file is missing. Run step 3 again; check
  `ls /var/lib/asterisk/sounds/custom/ivr/`.
- **Goes straight to the operator:** read the last lines of `/var/log/issabel-hubspot-ivr.log`.
  Typical causes: wrong API key or HubSpot token, no outbound access, `pipeline`/`dealstage` not valid.
- **HubSpot 400 error mentioning a property:** `pipeline` or `dealstage` is wrong; run `list_pipelines.py`.
- **Cloudflare 403 from the HubSpot proxy:** the server IP is being challenged by Cloudflare; allow it
  in the Cloudflare firewall rules (or add the IP to the allow list).
- **Recordings for failed calls** are in `/var/lib/issabel-hubspot-ivr/failed/`; they contain customer
  voice, so delete them once the order is handled.
