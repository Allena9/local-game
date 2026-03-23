# Catch Phrase LAN Game

This project is a terminal-based multiplayer Catch Phrase style game built in Python with a client-server architecture. The server listens on a chosen IP address and port, accepts multiple TCP client connections, processes player requests, tracks shared game state, and stays running even when a client disconnects. The active player receives a secret word from the server, while all clients can request public game state updates.

## Instructions for Build and Use

[Software Demo] https://youtu.be/MsxKfGtnGT4

Steps to build and/or run the software:

1. Make sure Python 3.11 or newer is installed.
2. Start the server from the project folder:
```bash
python3 server.py --host 0.0.0.0 --port 5050
```
3. Open one or more additional terminals and start clients:
```bash
python3 client.py --host 127.0.0.1 --port 5050 --name Alice
python3 client.py --host 127.0.0.1 --port 5050 --name Bob
```

Instructions for using the software:

1. Launch the server first, then connect one or more clients.
2. Join the game with `join <name>` or pass `--name` when starting the client.
3. Use `start` to begin the round, `state` to view public game status, `correct` when a team guesses the word, `pass` to skip a word, and `quit` to leave the server.

## Development Environment

To recreate the development environment, you need the following software and/or libraries with the specified versions:

* Python 3.11+
* Python standard library modules only: `socket`, `threading`, `json`, `argparse`, `pathlib`, `unittest`
* A terminal environment such as macOS Terminal, iTerm, or another shell that can run multiple Python processes

## Useful Websites to Learn More

I found these websites useful in developing this software:

* [Python socket documentation](https://docs.python.org/3/library/socket.html)
* [Python threading documentation](https://docs.python.org/3/library/threading.html)
* [Python json documentation](https://docs.python.org/3/library/json.html)

## Future Work

The following items I plan to fix, improve, and/or add to this project in the future:

* [ ] Add team-based scoring instead of tracking only per-player scores
* [ ] Add a lobby command to customize round rules or winning score
* [ ] Improve the client interface so public events and prompts are easier to read during live play
