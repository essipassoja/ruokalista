# Ruokalista — recipes, weekly dinners and grocery list

A small home web app for:

- **Recipes**: save the recipes we cook, with ingredients and steps
- **Next week's dinners**: pick a recipe for each day of the coming week
- **Groceries**: build the shopping list from the week's dinners, plus anything else we need

## Approach

Same as [sahkovahti](https://github.com/essipassoja/sahkovahti):

- Runs on the Raspberry Pi at home as a systemd service, always on
- A web page that works in the phone's browser, so it runs on both Apple and Android
  devices (and can be added to the home screen) — no app store builds
- Python 3.11+ standard library where possible, data in SQLite (`data/`), settings in `config.toml`
- Reachable from any device on the home network; sahkovahti uses port 8080, so this one should
  use another (e.g. 8081)
- Kept light on CPU, memory and SD card writes, so both apps fit on the same Pi until
  there's a reason to buy more hardware

## Status

Planning — no code yet.
