from __future__ import annotations
from abc import ABC, abstractmethod
from enum import StrEnum
import json
from typing import Any, Iterator, Optional
from uuid import UUID

from websockets.asyncio.server import serve, ServerConnection
from websockets.protocol import State

BOARD_WIDTH = 7
BOARD_HEIGHT = 6

QUEUE: list[Player] = []
GAMES: list[Game] = []


async def enqueue(player: Player):
    print("{} is now in queue ({} in queue)".format(player.id, len(QUEUE) + 1))

    if QUEUE:
        x_player, o_player = QUEUE.pop(), player
        game = Game(x_player, o_player)

        print("Game created between {} & {}".format(x_player.id, o_player.id))

        for player, disk in zip([x_player, o_player], Disk):
            player.transition_to(GamingPlayer(game, disk))
            await player.send(GameMessage(disk))

        GAMES.append(game)
    else:
        QUEUE.append(player)
        player.transition_to(QueuingPlayer())


def dequeue(player: Player):
    print("{} is no longer in queue ({} in queue)".format(player.id, len(QUEUE)))

    QUEUE.remove(player)
    player.transition_to(ChillingPlayer())


class Disk(StrEnum):
    X = "X"
    O = "O"

    def __invert__(self):
        if self == Disk.X:
            return Disk.O
        return Disk.X


class Conclusion:
    winner: Optional[Disk]

    def __init__(self, winner: Optional[Disk]) -> None:
        self.winner = winner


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
        if not (row := self.free_row_in(col)):
            raise Exception("TODO")

        self[[col, row]] = self.disk_to_play()
        self._turn += 1

        return self.check_for_conclusion()

    def disk_to_play(self) -> Disk:
        return Disk.X if self._turn % 2 == 0 else Disk.O

    def free_row_in(self, col: int) -> Optional[int]:
        for r, d in enumerate(self._state[col]):
            if d is None:
                return r

    def check_for_conclusion(self) -> Optional[Conclusion]:
        if disk := self.check_four_connected():
            return Conclusion(disk)

        if self._turn == BOARD_WIDTH * BOARD_HEIGHT:
            return Conclusion(None)

        return None

    def check_four_connected(self) -> Optional[Disk]:
        for col in range(BOARD_WIDTH):
            for row in range(BOARD_HEIGHT):
                disk = self._state[col][row]
                if disk is None:
                    continue

                if col <= BOARD_WIDTH - 4 and all(
                    self._state[col + i][row] == disk for i in range(4)
                ):
                    return disk
                if row <= BOARD_HEIGHT - 4 and all(
                    self._state[col][row + i] == disk for i in range(4)
                ):
                    return disk
                if (
                    col <= BOARD_WIDTH - 4
                    and row >= 3
                    and all(self._state[col + i][row - i] == disk for i in range(4))
                ):
                    return disk
                if (
                    col <= BOARD_WIDTH - 4
                    and row <= BOARD_HEIGHT - 4
                    and all(self._state[col + i][row + i] == disk for i in range(4))
                ):
                    return disk
        return None


class Player:
    _state: PlayerState
    _socket: ServerConnection

    def __init__(self, socket: ServerConnection):
        self._socket = socket
        self.transition_to(ChillingPlayer())

    def transition_to(self, state: PlayerState):
        self._state = state
        self._state.player = self

        print("{} is now a {}".format(self.id, type(state).__name__))

    async def handle_incomming(self, message: dict[str, Any]):
        await self._state.handle_incomming(message)

    async def disconnect(self):
        await self._state.disconnect()

    @property
    def id(self) -> UUID:
        return self._socket.id

    async def send(self, message: Message):
        await self._socket.send(message.json())


class PlayerState:
    @property
    def player(self) -> Player:
        return self._player

    @player.setter
    def player(self, player: Player):
        self._player = player

    async def handle_incomming(self, message: dict[str, Any]): ...
    async def disconnect(self): ...


class ChillingPlayer(PlayerState):
    async def handle_incomming(self, message: dict[str, Any]):
        match message["type"]:
            case "joinQueue":
                await enqueue(self.player)
            case _:
                raise Exception("TODO")


class QueuingPlayer(PlayerState):
    async def handle_incomming(self, message: dict[str, Any]):
        match message["type"]:
            case "leaveQueue":
                dequeue(self.player)
            case _:
                raise Exception("TODO")

    async def disconnect(self):
        dequeue(self.player)


class GamingPlayer(PlayerState):
    _game: Game
    _disk: Disk

    def __init__(self, game: Game, disk: Disk) -> None:
        super().__init__()
        self._game = game
        self._disk = disk

    async def handle_incomming(self, message: dict[str, Any]):
        match message["type"]:
            case "move":
                if self._game._board.disk_to_play() != self._disk:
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
        await self._game.forfeit(self.player)


class Game:
    _x_player: Player
    _o_player: Player

    def __init__(self, x_player: Player, o_player: Player):
        self._x_player = x_player
        self._o_player = o_player
        self._board = Board()

    async def start(self):
        for disk, player in self.players():
            await player.send(GameMessage(disk))

    async def play(self, col: int):
        if conclusion := self._board.play(col):
            await self.broadcast(FinalStateMessage(conclusion.winner, self._board))
        else:
            await self.broadcast(StateMessage(self._board))

    async def forfeit(self, player: Player):
        if not (disk := self.disk_of(player)):
            raise Exception("TODO")

        for _, player in self.players():
            player.transition_to(ChillingPlayer())

        await self.broadcast(FinalStateMessage(~disk, self._board))

    async def broadcast(self, message: Message):
        for _, player in self.players():
            if player._socket.state == State.OPEN:
                await player.send(message)

    def disk_to_play(self) -> Disk:
        return self._board.disk_to_play()

    def player_to_play(self) -> Player:
        return self.player_of(self.disk_to_play())

    def is_player_to_play(self, player: Player) -> bool:
        return player is self.player_to_play()

    def disk_of(self, player: Player) -> Optional[Disk]:
        for d, p in self.players():
            if p is player:
                return d

    def player_of(self, disk: Disk) -> Player:
        match disk:
            case Disk.X:
                return self._x_player
            case Disk.O:
                return self._o_player

    def players(self) -> Iterator[tuple[Disk, Player]]:
        yield Disk.X, self._x_player
        yield Disk.O, self._o_player


class Message(ABC):
    @abstractmethod
    def json(self) -> str: ...


class GameMessage(Message):
    _disk: Disk

    def __init__(self, disk: Disk) -> None:
        self._disk = disk

    def json(self) -> str:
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

    def json(self) -> str:
        return json.dumps(
            {
                "type": "state",
                "board": self._board._state,
                "disk": self._board.disk_to_play()(),
            }
        )


class FinalStateMessage(Message):
    _winner: Optional[Disk]
    _board: Board

    def __init__(self, winner: Optional[Disk], board: Board) -> None:
        self._winner = winner
        self._board = board

    def json(self) -> str:
        return json.dumps(
            {
                "type": "finalState",
                "winner": self._winner,
                "board": self._board._state,
            }
        )


async def callback(socket: ServerConnection):
    print("{} connected".format(socket.id))

    player = Player(socket)
    async for message in socket:
        print("{} sent `{}`".format(socket.id, message))
        await player._state.handle_incomming(json.loads(message))

    print("{} disconnected".format(socket.id))
    await player._state.disconnect()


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
