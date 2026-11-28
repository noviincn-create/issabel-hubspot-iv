# Issabel HubSpot IVR

Voice-ordering IVR for **Issabel 5.5**: the customer speaks an order, AI analyses it,
a Deal is created in **HubSpot**, and the customer hears a confirmation and is read a tracking code (no SMS).

See [PLAN.md](PLAN.md) for the flow, architecture and milestone checklist.

## Status
Work in progress — see milestones in PLAN.md.

## Configuration
Copy `config.example.ini` to `/etc/issabel-hubspot-ivr/config.ini`, fill in the values and `chmod 600` it.
Secrets are never stored in the repository.
