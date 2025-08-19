from __future__ import annotations
from typing import Optional
from enum import StrEnum
import json

from websockets.asyncio.server import serve, ServerConnection

BOARD_WIDTH = 7
BOARD_HEIGHT = 6

QUEUE: list[Player] = []
GAMES: list[Game] = []

async def enqueue(player: Player):
    print("{} is now in queue".format(player._socket.remote_address))

    if QUEUE:
        game = Game(QUEUE.pop(), player)
        print("Game created between {} & {}".format(game._players[0]._socket.remote_address, game._players[1]._socket.remote_address))
        GAMES.append(game)
        await game.start()
    else:
        QUEUE.append(player)
        player._status = PlayerStatus.IN_QUEUE

def dequeue(player: Player):
    QUEUE.remove(player)

class Disk(StrEnum):
    X = "X"
    O = "O"

class Board:
    _state: list[list[Optional[Disk]]]
    _turn: int = 0

    def __init__(self):
        self._state = [[None for _ in range(BOARD_HEIGHT)] for _ in range(BOARD_WIDTH)]

    def __getitem__(self, index: list[int]) -> Optional[Disk]:
        return self._state[index[0]][index[1]]

    def __setitem__(self, index: list[int], item: Optional[Disk]):
        self._state[index[0]][index[1]] = item

    def play(self, col: int):
        row = self.free_row_in(col)

        if row is None:
            raise Exception("TODO")

        self[[col, row]] = self.to_play()
        self._turn += 1

    def to_play(self) -> Disk:
        return Disk.X if self._turn % 2 == 0 else Disk.O

    def free_row_in(self, col: int) -> Optional[int]:
        for (r, d) in enumerate(self._state[col]):
            if d is None:
                return r

class PlayerStatus(StrEnum):
    CHILLING = "Chilling"
    IN_QUEUE = "InQueue"
    IN_GAME = "InGame"

class Player:
    _socket: ServerConnection
    _status: PlayerStatus
    _game: Optional[Game] = None

    def __init__(self, socket: ServerConnection):
        self._socket = socket
        self._status = PlayerStatus.CHILLING

    async def send(self, message: Message):
        await self._socket.send(message.__encode__())

    def set_game(self, game: Game):
        assert self._status is not PlayerStatus.IN_GAME and self._game is None
        self._status = PlayerStatus.IN_GAME
        self._game = game

    def is_me(self) -> bool:
        return self._game.is_player(self)


async def callback(socket: ServerConnection):
    player = Player(socket)
    await enqueue(player)

    async for message in socket:
        print("Recived `{}` from {} ({})".format(message, socket.remote_address, player._status, ))

        message = json.loads(message)
        
        match message["type"]:
            case "joinQueue":
                await enqueue(player)
            case "quitQueue":
                dequeue(player)
            case "move":
                await player._game.play(message["col"])

class Game:
    _players: list[Player]

    def __init__(self, x: Player, o: Player):
        self._players = [x, o]
        self._board = Board()

    async def start(self):
        for player, disk in zip(self._players, [Disk.X, Disk.O]):
            await player.send(GameMessage(disk))
            player.set_game(self)

    async def play(self, col: int):
        self._board.play(col)
        await self.broadcast_state()

    async def broadcast_state(self):
        for player in self._players:
            await player.send(StateMessage(self._board))

    def is_player(self, player: Player) -> bool:
        return player is self._players[self._board._turn % 2]

class Message():
    def __encode__(self) -> str:
        raise NotImplementedError()

class GameMessage(Message):
    _disk: Disk

    def __init__(self, disk: Disk) -> None:
        self._disk = disk

    def __encode__(self) -> str:
        return json.dumps({
            "type": "game",
            "disk": self._disk,
        })
    
class StateMessage(Message):
    _board: Board

    def __init__(self, board: Board) -> None:
        self._board = board

    def __encode__(self) -> str:
        return json.dumps({
            "type": "state",
            "board": self._board._state,
            "disk": self._board.to_play(),
        })

async def main():
    host = "localhost"
    port = 8765

    print("Serving Connect 4 on {host} port {port} (ws://{host}:{port}/)".format(host=host, port=port))

    async with serve(callback, host, port) as server:
        await server.serve_forever()

if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
