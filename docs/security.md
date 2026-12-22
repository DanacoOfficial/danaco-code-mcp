[← Danaco Code MCP](../README.md) · [Polski](security.pl.md)

# Security

| | |
|---|---|
| **Protected paths** | Files with secrets and keys are refused without showing their content. |
| **Masked results** | Credentials found in the result of a tool are hidden before the agent sees them. |
| **Changes to files** | An existing file must be read first. The write is atomic, and `Edit` can undo a change. |
| **Assignment** | A profile sees only the programs and machines assigned to it. When the assignment of machines cannot be read, none is available. |
| **Separate machines** | Risky work runs in a virtual machine that is deleted with its data. |
| **Remote users** | They get only programs and machines, never the disk or the shell of the server. |
| **Journal** | Calls are recorded in the activity log of the session. |

Vulnerabilities are reported privately: see the [security policy](../SECURITY.md).
