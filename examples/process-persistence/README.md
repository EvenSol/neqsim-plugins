# Two-stage separation, in NeqSim's own JSON format

`two-stage-separation.json` is a NeqSim process definition (a `fluid` block and an ordered `process` list). It is the file a user keeps between sessions. It holds no results.

Run it with the NeqSim MCP server from the session skill (see `docs/process-models.md`):

```sh
python -c "import json;print(json.dumps({'processJson': json.load(open('PATH/two-stage-separation.json'))}))" \
  | python scripts/mcp_stdio.py --call runProcess
```

The MCP `runProcess` tool takes the JSON as its `processJson` argument. Expected result with NeqSim 3.32.0 (the same as with 3.31.0): status `success`, no warnings, LP separator liquid 45,183 kg/hr at 41.1 °C.
