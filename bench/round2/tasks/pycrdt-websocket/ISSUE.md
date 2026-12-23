# One broken client disrupts a room for everybody else

When several clients share a `YRoom` and sending to one of them fails (typically because it has just gone away), the other clients suffer too. After a document change the whole room goes down. After an awareness message, the client that sent it is dropped, and other clients may never see the message.

```py
class Broken:
    path = "broken"

    async def send(self, message):
        raise RuntimeError("connection lost")

async with YRoom() as room:
    await room.ydoc_observed.wait()
    room.clients.update({Broken(), healthy_client})
    room.ydoc.get("map", type=Map)["key"] = "value"
    await sleep(1)  # never completes normally: the room is torn down with the RuntimeError
```

## Expected behaviour

When the room relays something to its clients, a failed delivery concerns only that one delivery. This holds for document updates, whether made on the server or by a client, and for awareness messages received from a client, including the one announcing that a client leaves. It holds for any ordinary exception (`Exception` subclass) raised by the client's `send`, at once or after some waiting, and however the room is run (`async with room` or `start()`/`stop()`).

- The room keeps running, every other client gets that message and later ones, and the client the message came from continues to be served. Its message still takes effect in the room's document or awareness.
- Relayed messages also go back to their originator (except its own leave announcement, as today). If that delivery is the one that fails, the same rule applies: the originator continues to be served.
- A failed delivery does not remove the client from the room. It remains in `room.clients` until its own `serve` ends, and later messages are still sent to it.
- Each failed delivery is reported on the room's logger as an error record that contains the client's `path` and has the original exception attached as `exc_info`. It is not passed to `exception_handler` or `on_message_error`.

## What should stay as it is

- The sync exchange between the room and a single client is not relaying. If sending the initial sync message, or the reply to that client's sync request, fails, that client's `serve` still ends, the client leaves `room.clients`, and the exception goes to `exception_handler`, propagating out of `serve` unless the handler returns `True`.
- A client whose `send` is slow does not hold up delivery to the others or the processing of further messages, and it still gets its messages once it catches up, even if another client's delivery failed meanwhile.
