from __future__ import annotations
from typing import Any, Optional
from enum import StrEnum
import json

from websockets.asyncio.server import serve, ServerConnection

BOARD_WIDTH = 7
BOARD_HEIGHT = 6

QUEUE: list[Player] = []
GAMES: list[Game] = []


async def enqueue(player: Player):
    print(
        "{} is now in queue ({} in queue)".format(
            player._socket.remote_address, len(QUEUE) + 1
        )
    )

    if QUEUE:
        players = [QUEUE.pop(), player]
        game = Game(*players)

        print(
            "Game created between {} & {}".format(
                players[0]._socket.remote_address, players[1]._socket.remote_address
            )
        )

        for player, disk in zip(players, [Disk.X, Disk.O]):
            player.transition_to(GamingPlayer(game, disk))
            await player.send(GameMessage(disk))

        GAMES.append(game)
    else:
        QUEUE.append(player)
        player.transition_to(QueuingPlayer())


def dequeue(player: Player):
    print(
        "{} is no longer in queue ({} in queue)".format(
            player._socket.remote_address, len(QUEUE)
        )
    )

    QUEUE.remove(player)
    player.transition_to(ChillingPlayer())


class Disk(StrEnum):
    X = "X"
    O = "O"

    def __invert__(self):
        if self == Disk.X:
            return Disk.O
        return self.X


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
        if (row := self.free_row_in(col)) is None:
            raise Exception("TODO")

        self[[col, row]] = self.to_play()
        self._turn += 1

    def to_play(self) -> Disk:
        return Disk.X if self._turn % 2 == 0 else Disk.O

    def free_row_in(self, col: int) -> Optional[int]:
        for r, d in enumerate(self._state[col]):
            if d is None:
                return r


class Player:
    _state: PlayerState
    _socket: ServerConnection

    def __init__(self, socket: ServerConnection):
        self._socket = socket
        self.transition_to(ChillingPlayer())

    def transition_to(self, state: PlayerState):
        self._state = state
        self._state._player = self

        print(
            "{} is now a {}".format(
                self._socket.remote_address, self._state.__class__.__name__
            )
        )

    async def handle_incomming(self, message: dict[str, Any]):
        await self._state.handle_incomming(message)

    async def disconnect(self):
        await self._state.disconnect()

    async def send(self, message: Message):
        await self._socket.send(message.__encode__())


class PlayerState:
    _player: Player = None

    async def handle_incomming(self, message): ...
    async def disconnect(self): ...


class ChillingPlayer(PlayerState):
    async def handle_incomming(self, message):
        match message["type"]:
            case "joinQueue":
                await enqueue(self._player)
            case _:
                raise Exception("TODO")


class QueuingPlayer(PlayerState):
    async def handle_incomming(self, message):
        match message["type"]:
            case "leaveQueue":
                dequeue(self._player)
            case _:
                raise Exception("TODO")

    async def disconnect(self):
        dequeue(self._player)


class GamingPlayer(PlayerState):
    _game: Game
    _disk: Disk

    def __init__(self, game: Game, disk: Disk) -> None:
        super().__init__()
        self._game = game
        self._disk = disk

    async def handle_incomming(self, message):
        match message["type"]:
            case "move":
                if self._game._board.to_play() != self._disk:
                    raise Exception("TODO")

                await self.play(message["col"])
            case "forfeit":
                await self.forfeit()
            case _:
                raise Exception("TODO")

    async def disconnect(self):
        await self.forfeit()

    async def play(self, col: int):
        await self._game.play(col)

    async def forfeit(self):
        await self._game.forfeit(self._disk)


async def callback(socket: ServerConnection):
    print("{} connected".format(socket.remote_address))

    player = Player(socket)
    async for message in socket:
        print("{} sent `{}`".format(socket.remote_address, message))
        await player._state.handle_incomming(json.loads(message))

    await player._state.disconnect()


class Game:
    _players: list[Player]

    def __init__(self, x: Player, o: Player):
        self._players = [x, o]
        self._board = Board()

    async def start(self):
        for player, disk in zip(self._players, [Disk.X, Disk.O]):
            await player.send(GameMessage(disk))

    async def play(self, col: int):
        self._board.play(col)
        await self.broadcast(StateMessage(self._board))

    async def forfeit(self, disk: Disk):
        for player in self._players:
            player.transition_to(ChillingPlayer())

        await self.broadcast(FinalStateMessage(~disk, self._board))

    async def broadcast(self, message: Message):
        for player in self._players:
            await player.send(message)

    def is_player(self, player: Player) -> bool:
        return player is self._players[self._board._turn % 2]


class Message:
    def __encode__(self) -> str:
        raise NotImplementedError()


class GameMessage(Message):
    _disk: Disk

    def __init__(self, disk: Disk) -> None:
        self._disk = disk

    def __encode__(self) -> str:
        return json.dumps(
            {
                "type": "game",
                "disk": self._disk,
            }
        )


class StateMessage(Message):
    _board: Board

    def __init__(self, board: Board) -> None:
        self._board = board

    def __encode__(self) -> str:
        return json.dumps(
            {
                "type": "state",
                "board": self._board._state,
                "disk": self._board.to_play(),
            }
        )


class FinalStateMessage(Message):
    _winner: Optional[Disk]
    _board: Board

    def __init__(self, winner: Optional[Disk], board: Board) -> None:
        self._winner = winner
        self._board = board

    def __encode__(self) -> str:
        return json.dumps(
            {
                "type": "finalState",
                "winner": self._winner,
                "board": self._board._state,
            }
        )


async def main():
    host = "localhost"
    port = 8765

    print(
        "Serving Connect 4 on {host} port {port} (ws://{host}:{port}/)".format(
            host=host, port=port
        )
    )

    async with serve(callback, host, port) as server:
        await server.serve_forever()


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())
