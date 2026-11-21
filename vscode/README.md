# SPUlse for VS Code

Debug a StreamPU sequence from the editor. See [docs/guide/vscode.md](../docs/guide/vscode.md).

Plain JavaScript, no build. Try it: open the `vscode/` folder in VS Code and press F5 (Extension Development Host).
Package it: `npx @vscode/vsce package` in this folder, then `code --install-extension spulse-<version>.vsix` (details: [docs/guide/ides.md](../docs/guide/ides.md)).
