# Meta Perks

[Deep Rock Galactic on mod.io](https://mod.io/g/drg/m/meta-perks-dont-ocupy-slots) · Steam · UE 4.27

Dash and Iron Will are available during a mission without taking up active slots. The host can also enable Resupplier, Vampire and Born Ready. Each player keeps their own HUD preferences.

## Using the mod

Install the same release on the host and every guest. In the Space Rig, open Mod Hub with **H** and select **Meta Perks**. Configure before starting a mission.

- **Team perks** controls the passives for missions you host. The equipment grid uses the choices stored on the local PC. A guest's saved preferences can differ from the host's.
- **HUD layout** defaults to middle right. Select Top left for the alternate preset. Custom X and Y take priority over both presets. Scale ranges from 50% to 150%, rotation from −180° to 180°. Both lines move together.
- **Diagnostics** shows the last setup stage recorded on this PC. A successful setup means the registration code ran. It cannot confirm that the player actually triggered the abilities. If the client never receives its worker, the previous record may remain.

## Source and build

The game runs cooked Blueprints. Python generates the UE4.27 instructions at build time. The six JSON documents in `base/` are the mod's own 1.0 Blueprint exports. Import references point to the installed game and Mod Hub. The original mod PAK supplies the matching asset registry.

- `mission.py` handles host setup, ownership, rank exchange, transient perks and HUD state updates.
- `hud.py` creates the settings controls and viewport layout.
- `spacerig.py` disables matching perk selection tiles in the grid.
- `diagnostics.py` records one local stage in `MetaPerks_LastMission`, separate from the settings slot.
- `blueprint.py` and `graphs.py` assemble the graphs and relocate branches and delay callbacks.

Use Python 3.7 or newer, UAssetGUI 1.1.0 and repak 0.2.3. The 1.0 PAK has SHA-256 `99f192f76d04f8c5fd69d9d846534e19f5710e584c4a4c42939ea1d78d17bddb`. The package was originally built as 0.15.

```powershell
python -m unittest -v
python build.py --base "path/to/v1.0/DRGDashTrace.pak" --uassetgui "path/to/UAssetGUI.exe" --repak "path/to/repak.exe"
```

The build checks the serialized Blueprints, re-reads all 13 PAK entries and verifies the ZIP in `dist/`. For local development put the PAK in `FSD/Mods/DRGDashTrace/` and enable DRGDashTrace plus Mod Hub in the game's mod menu. Disable the subscribed release when testing a local copy.

## Validation for 1.1.0

The automated suite checks branch addresses, callbacks, 16 simulated guest states, rank bounds, menu behavior and cleanup instructions. It cannot simulate UE replication, rendering, input or garbage collection.

Before marking a release tested, run solo, join from the Space Rig, join a mission in progress, disconnect and rejoin. Test native active slots both occupied and empty. Verify Dash cooldown and one Iron Will use per mission. Repeat with each passive enabled and disabled. Inspect the equipment grid, test both HUD presets, rotate at the edges and return to the rig several times. Compare memory after equivalent idle periods. Disable the mod and verify the saved loadout is unchanged.

The server accepts a first rank report from the owning client and clamps each value to 0–3. It cannot independently verify the client's purchases. The host chooses the passive mask. The gameplay code uses the mission's transient equipped-perk list and restores its Dash cooldown override when the actor ends, provided another mod has not changed the value.
