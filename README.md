# Issabel HubSpot IVR

Voice-ordering IVR for **Issabel 5.5**: the customer speaks an order, AI analyses it,
a Deal is created in **HubSpot**, and the customer is read back the order title and a tracking code
(no SMS).

```
call → Dialplan → AGI (Python 3.6, stdlib only)
         → GapGPT speech-to-text (gapgpt/whisper-1)
         → GapGPT analysis (gpt-6-luna)  → unclear? "please explain again" (once), then operator
         → HubSpot: create Deal (api2.novincn.ir)
         → GapGPT text-to-speech → read title + tracking code (twice)
```

- Plan and milestone checklist: [PLAN.md](PLAN.md)
- Install, configure and test-call checklist: [docs/INSTALL.md](docs/INSTALL.md)
- Run the tests: `python3 -m unittest discover -s tests -t .`

## Layout
| Path | Purpose |
|------|---------|
| `agi/ivr_order.py` | AGI entry point called by the Dialplan |
| `ivr/` | flow, AGI client, GapGPT, HubSpot, audio, prompts, tracking code |
| `asterisk/extensions_custom.conf` | Dialplan context `ivr-hubspot-order` |
| `tools/` | `make_prompts.py`, `list_pipelines.py` |
| `install.sh` | Installer for Issabel 5.5 |

## Security
Secrets live only in `/etc/issabel-hubspot-ivr/config.ini` (chmod 600); `config.ini` is git-ignored.
