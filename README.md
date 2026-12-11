# diagram-maker-mcp: Mermaid diagrams from your code

**diagram-maker-mcp is an MCP server that lets Claude, Cursor and other AI assistants turn Python classes, SQL schemas and folder structures into Mermaid diagrams that GitHub displays automatically.**

```bash
pip install git+https://github.com/NHTanvir/diagram-maker-mcp
claude mcp add diagram-maker -- diagram-maker-mcp
```

Then ask: *"Draw an ER diagram of ./schema.sql"*

No dependencies, no API key, Python 3.10 or later. Works with Claude Code, Claude Desktop, Cursor and any other MCP client that runs stdio servers.

## Tools

| Tool | What it does |
|---|---|
| `class_diagram` | Draw a Mermaid class diagram of the Python classes in a folder. |
| `table_diagram` | Draw a Mermaid ER diagram from the CREATE TABLE statements in a SQL file. |
| `folder_diagram` | Draw a Mermaid diagram of a folder structure. |

## Other MCP clients

```json
{ "mcpServers": { "diagram-maker": { "command": "diagram-maker-mcp" } } }
```

## FAQ

### Does it change anything?

No. It reads files and returns the diagram as text. Code is parsed, never run.

### What are its limits?

Class diagrams cover Python. SQL is read with patterns, so unusual `CREATE TABLE` statements may be drawn incompletely.

## Develop

```bash
python -m unittest discover -s tests
```

MIT licensed. Early release (0.1.0): bug reports are welcome.

