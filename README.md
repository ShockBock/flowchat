# Flowchat

A node-based editor for branching dialogue between a player and an NPC, in the style of
Fallout 1, 2 and New Vegas. Each node is one NPC line plus the player's possible responses.
Dialogues are saved as readable `.txt` scripts.

## Install and run

Get the files with `git clone https://github.com/ShockBock/flowchat.git`, or Code > Download ZIP
on GitHub. Then follow the steps for your system. The install step is needed only once.

Flowchat is written in Python 3 and uses GTK 3. If something is missing, the launcher says what
to install.

### Linux

1. Install what it needs. Linux Mint and most Ubuntu desktops already have it.

   | System | Command |
   |---|---|
   | Mint, Ubuntu, Debian | `sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0` |
   | Fedora | `sudo dnf install python3-gobject python3-cairo gtk3` |
   | Arch | `sudo pacman -S python-gobject python-cairo gtk3` |

2. Double-click `Flowchat-Linux.sh` and choose Run, or in a terminal:

   ```bash
   ./Flowchat-Linux.sh
   ```

### Windows

1. Install [MSYS2](https://www.msys2.org) in its default folder, `C:\msys64`.
2. Open **MSYS2 UCRT64** from the Start menu and run:

   ```bash
   pacman -S mingw-w64-ucrt-x86_64-python mingw-w64-ucrt-x86_64-python-gobject mingw-w64-ucrt-x86_64-python-cairo mingw-w64-ucrt-x86_64-gtk3
   ```

3. Double-click `Flowchat-Windows.bat`. If Windows warns about an unknown publisher, choose
   More info > Run anyway.

If MSYS2 is in another folder, set the `MSYS2_ROOT` environment variable to it.

### Mac

1. Install [Homebrew](https://brew.sh), then in Terminal run:

   ```bash
   brew install python pygobject3 gtk+3
   ```

2. Double-click `Flowchat-Mac.command`. If macOS blocks it, open System Settings > Privacy &
   Security and choose Open Anyway, or run it from Terminal:

   ```bash
   sh Flowchat-Mac.command
   ```

Command works in place of Ctrl in the shortcuts below. Homebrew has no ready-made GTK for Intel
Macs, so there it is built from source, which takes a long time.

### Opening a dialogue directly

All three launchers take a file, for example `./Flowchat-Linux.sh dialogues/harold.txt`. On
Windows you can also drop a dialogue onto the `.bat`.

## Use

| Action | How |
|---|---|
| Open a node | Click its body |
| Select a node | Click its name bar |
| Rename a node | Double-click its name bar |
| Close it | Esc, its ▾ button, or click empty space |
| Next / new response | Enter in a response |
| Link a response | Drag its socket (right) onto another node |
| Follow-up node | Drag its socket to empty space |
| End the dialogue | Tick END under the response |
| Low-intelligence response | Tick DUMB under the response; its wire turns brown |
| Unlink | Drag the wire off its input socket, or right-click the wire |
| Add node | Shift+A, or right-click empty space |
| Delete | Delete key, for whatever is selected |
| Set start, test-run from here | Right-click a node |
| Select several | Drag a box, or Shift+click; Ctrl+A for all |
| Undo / redo | Ctrl+Z / Ctrl+Shift+Z |
| Pan and zoom | Middle-drag or Space+drag; wheel zooms; Home shows everything |

An open node keeps its size on screen at any zoom, so it is always readable. The status bar
counts responses that lead nowhere yet. A small map appears when part of the dialogue is out
of view; click it to jump.

Node names have no spaces or punctuation, because other tools read them from the script:
"Bob's tree" becomes `Bobs_tree`.

## DUMB responses

A character is dumb or not for the whole dialogue. Dumb characters get only DUMB responses;
everyone else gets only the others. In a node that only DUMB responses lead to, new and
still-empty responses start with DUMB ticked. Anything already written is left alone.

## Groups

| Action | How |
|---|---|
| Group nodes | Select them, then Ctrl+J |
| Add to a group | Drag a node in, or select nodes and one group, then Ctrl+J |
| Remove from a group | Drag the node out |
| Edit the title | Double-click it |
| Colour the nodes' title bars | The square by the title: 24 colours, or RGB… for any other |
| Collapse, expand | The triangle by the title |
| Move | Drag the pane; its nodes come along |
| Ungroup, or delete with nodes | Right-click the pane |

The middle of the node decides whether it is in or out. A group disappears with its last
node. The Delete key takes away the group but keeps its nodes. The START node cannot be in a group.

## Tools

* **Arrange** lays everything out in columns from the start node, keeping groups together.
* **Group node rename** names the nodes in the selected groups after the group, by the rules
  in `CLAUDE.md`. A node reached by several routes is named by the shortest one.

## Test-run

Plays the dialogue as the Fallout games show it: NPC above, responses below. Click a response
or press its number; Backspace goes back. Conditions are free text, so tick the ones that
should count as met. If START has a DUMB response there is a Dumb button, which goes back to
START and plays as a dumb character. Restart picks up edits made since. If no response is available it shows
`[Done]`, as the games do.

## Bug-fixing

Lists problems and updates as you edit; click one to go to it. It finds unlinked and empty
responses, empty NPC lines, nodes that cannot be reached, loops with no way out, nodes with
no responses, nodes where every response has a condition, and places where a dumb or a normal
character would be left with nothing to say.

## File format

Every saved file starts with comments describing the format. In short:

```
start: node_1

node node_1:
    pos: 80, 80
    npc: "Well, well. Another wastelander come to gawk at the old ghoul?"
    choice: "[Speech] You look like a man who knows things."
        condition: "speech >= 50"
        goto: node_3
    choice: "I'll be going."
        goto: END
endnode
```

Text values are JSON strings. DUMB responses also have a `dumb: yes` line. `goto` is a node id, `END`, or `NONE` (not linked yet).
Groups are saved as `group:` blocks at the end, which
other tools can ignore. Conditions are free text; the editor does not check them. Comments you add by hand are not
kept when the editor saves.

`flowchat/script.py` reads and writes the format and has no GUI imports:

```python
from flowchat import script
dialogue, warnings = script.loads(open('dialogues/harold.txt', encoding='utf-8').read())
```

## Code

* `script.py`: file format
* `model.py`: document, undo, saving, arrange
* `naming.py`: node names and the group rename rules
* `check.py`: the problem scanner
* `render.py`: closed nodes and wires
* `panel.py`: the open node
* `canvas.py`: view, mouse and keyboard
* `colours.py`: the group colour menu
* `play.py`, `bugs.py`: the Test-run and Bug-fixing windows
* `app.py`: window, toolbar and dialogs

## Tests

```bash
python3 -m unittest discover tests
python3 tests/ui_check.py       # opens a window briefly
```

## Licence

[MIT](LICENSE)
