# NeqSim plugin 0.1.16

This update keeps the Java runner, Python wheel and public workflow catalog pinned to the same revisions as 0.1.15.

## Changes

- Save portable E300 cases in a configured private project directory and reopen them after restarting the local MCP server. See the [process guide](docs/process-models.md).
- Preserve equipment temperatures when reading canonical and legacy E300 inputs.
- Check the required deployment profile inside local MCP sessions and reject ambiguous launch settings. The wet-gas study can use local MCP when a managed runner is unavailable.
- Check the resolved hydrate feed and thermodynamic model before comparing results. Report MEG suppression error separately at matched pressures.

## Still open in 3.32.0

- `useCompressorChart: true` with no map fails with only "Failed to run unit operation".
- A `runProcess` reply for about 20 units is still trimmed. Check `truncation`.
- Gas injection and gas lift lines cannot be studied with the `surf-study` toolkit.
- `runDynamic` can report `passed` for a result that is not physical. Read the trends ([NeqSim-Colab #530](https://github.com/EvenSol/NeqSim-Colab/issues/530)).
- The JSON builder does not wire `SimpleTEGAbsorber` (no gas-out or liquid-out), so the TEG library case uses a trayed column as contactor ([#528](https://github.com/EvenSol/NeqSim-Colab/issues/528)).
- A JSON `DistillationColumn` reads `reboilerTemperature` and `condenserTemperature` as kelvin whatever unit is given, and the gate still passes. Give kelvin ([#529](https://github.com/EvenSol/NeqSim-Colab/issues/529)).
- `DrawioPfdExporter` leaves blocking layout defects on a TEG loop and a gas/liquid boundary swap on the 22-unit case ([#531](https://github.com/EvenSol/NeqSim-Colab/issues/531)).

## Upgrade

Replace the session plugin with `neqsim.zip`, or update both `neqsim` and `neqsim-community` from `neqsim-public-packs.zip`. The standalone `neqsim-gas-water-study.zip` includes both archives. Install `neqsim==3.32.0` for the direct Python route. Keep older replay files with their original plugin and source revisions. Changing the version in a saved file invalidates its checksum. The public wet-gas case, the two-stage separation example and the gas network example gave the same numbers on 3.31.0 and 3.32.0.
