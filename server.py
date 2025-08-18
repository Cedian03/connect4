from websockets.asyncio.server import serve, ServerConnection

async def callback(socket: ServerConnection):
    async for message in socket:
        print("Recived {} from {}".format(message, socket.remote_address))
        await socket.send(message)

async def main():
    print("Hello from server!")

    async with serve(callback, "localhost", 8765) as server:
        await server.serve_forever()

if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
