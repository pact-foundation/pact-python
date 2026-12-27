# Message Pacts

This guide shows how to test services that exchange messages. It covers testing a consumer of asynchronous or synchronous messages, and verifying the provider that produces them.

Pact can verify interactions that are not HTTP requests. Message interactions describe the messages exchanged between services, independently of the transport that carries them, such as a queue, a topic, or a request/response protocol like gRPC or WebSockets. Pact focuses on the contents and metadata of those messages. For the general concept, see [Message Pact](https://docs.pact.io/getting_started/how_pact_works#non-http-testing-message-pact) in the Pact documentation.

There are two kinds of message interaction:

-   **Asynchronous messages** are one-way. The provider produces a message, and the consumer processes it. The consumer is the service that reads the message, sometimes called the subscriber.
-   **Synchronous messages** are request/response exchanges that do not travel over HTTP. The consumer sends a request message to the provider, and the provider returns one or more response messages.

> [!NOTE]
>
> Pact Python v3 no longer has a dedicated `MessageConsumer` class. A single [`Pact`][pact.Pact] instance can describe HTTP, asynchronous message, and synchronous message interactions. The kind of interaction is chosen by the second argument to [`upon_receiving`][pact.pact.Pact.upon_receiving]: `"HTTP"` (the default), `"Async"`, or `"Sync"`.

Unlike HTTP consumer tests, message consumer tests do not start a mock server with `pact.serve()`. Instead, [`Pact.verify`][pact.pact.Pact.verify] passes each generated message to a handler function that calls the code under test.

## Test Asynchronous Consumers

The consumer test describes the message the consumer expects to receive, then checks that the consumer can handle it.

Consider a consumer that processes a `user.created` event. The handler that processes the decoded message might look like this:

```python
from typing import Any


def handle_user_created(event: dict[str, Any]) -> str:
    """Process a user.created event and return the created user's ID."""
    if event.get("type") != "user.created":
        raise ValueError(f"Unexpected event type: {event.get('type')!r}")
    return str(event["user_id"])
```

The Pact test for this handler is:

```python
import json
from pathlib import Path

from pact import Pact, match


def test_user_created_message() -> None:
    pact = Pact("user-event-consumer", "user-event-provider")

    (
        pact
        .upon_receiving("a user created event", "Async")  # (1)
        .given("a user has been created")
        .with_body(  # (2)
            {
                "type": "user.created",
                "user_id": match.str("123"),
            },
            content_type="application/json",
        )
        .with_metadata(contentType="application/json")  # (3)
    )

    def handler(body: str | bytes | None, metadata: dict[str, object]) -> None:  # (4)
        assert body is not None
        event = json.loads(body)
        assert handle_user_created(event) == "123"

    pact.verify(handler, "Async")  # (5)
    pact.write_file(Path(__file__).parent / "pacts")  # (6)
```

1.  The second argument, `"Async"`, creates an asynchronous message interaction. The description must be unique within the Pact, and it is the name the provider verification uses to identify the message.

2.  `with_body` sets the message contents. A dictionary is serialised as JSON. Matchers from the `match` module work here in the same way as for HTTP bodies, so the contract can describe the shape of the message rather than one exact value.

3.  `with_metadata` records metadata that travels with the message, such as a content type or a queue name. It accepts a dictionary, keyword arguments, or both.

4.  The handler receives the generated message body and the message metadata. The body is a `str`, `bytes`, or `None`. Metadata values that are valid JSON are decoded, and the dictionary is empty when the interaction has no metadata. The handler should pass the message to the consumer code and assert the result. Dependencies such as a database are typically mocked here, as in any other unit test.

5.  `verify` calls the handler once for each asynchronous message interaction. If the handler raises an exception, verification fails with a `PactVerificationError`. Pass `raises=False` to receive the list of errors instead of raising.

6.  `write_file` writes the Pact file that the provider test later verifies. `verify` does not write it. In a larger test suite, the `Pact` instance is typically created in a fixture, which calls `write_file` during clean-up. See the [consumer test](consumer.md#consumer-test) for an example.

Asynchronous messages have no response, so there is no `will_respond_with` call.

## Test Synchronous Consumers

A synchronous message interaction has a request and one or more responses. The request is the message the consumer sends to the provider, and the responses are the messages the provider sends back. Examples include a gRPC call or a WebSocket exchange.

Consider a client that uploads files. It takes a `send` function, which delivers a message over the real transport and returns the reply:

```python
import json
from collections.abc import Callable


class UploadClient:
    """Upload files by exchanging messages with the upload service."""

    def __init__(self, send: Callable[[bytes], str | bytes]) -> None:
        self._send = send

    def upload(self, filename: str, size: int) -> str:
        """Request an upload and return its ID."""
        request = json.dumps({"filename": filename, "size": size})
        response = json.loads(self._send(request.encode()))
        return str(response["id"])
```

In the Pact test, define the request first, then call `will_respond_with()` and define the expected response:

```python
import json
from pathlib import Path

from pact import Pact, match


def test_upload_request() -> None:
    pact = Pact("upload-consumer", "upload-provider")

    (
        pact
        .upon_receiving("a file upload request", "Sync")  # (1)
        .given("the upload service is available")
        .with_body(  # (2)
            {
                "filename": match.str("document.pdf"),
                "size": match.int(1024),
            },
            content_type="application/json",
        )
        .will_respond_with()  # (3)
        .with_body(  # (4)
            {
                "id": match.str("upload-1"),
                "message": match.str("Upload successful"),
            },
            content_type="application/json",
        )
    )

    [response] = [  # (5)
        contents.contents
        for interaction in pact.interactions("Sync")
        for contents in interaction.response_contents
    ]
    assert response is not None

    def handler(body: str | bytes | None, metadata: dict[str, object]) -> None:  # (6)
        assert body is not None

        def send(request: bytes) -> str | bytes:
            assert json.loads(request) == json.loads(body)
            return response

        assert UploadClient(send).upload("document.pdf", 1024) == "upload-1"

    pact.verify(handler, "Sync")  # (7)
    pact.write_file(Path(__file__).parent / "pacts")
```

1.  The second argument, `"Sync"`, creates a synchronous message interaction.

2.  Before `will_respond_with()`, `with_body` sets the request message.

3.  `will_respond_with()` switches the interaction to its response part. It takes no status code, because a synchronous message is not an HTTP response. The request and response can also be selected explicitly with `part="Request"` or `part="Response"`.

4.  After `will_respond_with()`, `with_body` sets the expected response message. This response is stored in the Pact file so that the provider can be checked against it.

5.  [`Pact.interactions`][pact.pact.Pact.interactions] gives access to the generated response. `verify` only passes the request to the handler, so the test reads the response itself. Read the contents while iterating, as the interaction is only valid until the iterator is discarded.

6.  The handler receives the generated _request_ and its metadata. Here, `send` stands in for the transport: it checks that the client sent the request in the contract, and replies with the response in the contract. The handler's return value is not used.

7.  `verify` calls the handler once for each synchronous message interaction. An exception raised by the handler fails the interaction.

## Verify the Provider

On the provider side, the provider is the service that produces the message. For an asynchronous message, that is the message it publishes. For a synchronous message, that is the response it returns. Verification checks that this message matches what the consumer recorded.

Pact talks to message producers over a small HTTP endpoint, because the real transport is not relevant to the contract. [`Verifier.message_handler`][pact.verifier.Verifier.message_handler] lets Pact Python host that endpoint, so the provider test can supply a Python function instead of running its own HTTP server.

### Use One Function

A single function can produce every message. Pact Python inspects its signature and passes the arguments described by [`MessageProducerArgs`][pact.types.MessageProducerArgs]:

```python
import json
from pathlib import Path
from typing import Any

from pact import Verifier
from pact.types import Message


def produce_message(
    name: str,  # (1)
    metadata: dict[str, Any] | None,  # (2)
) -> Message:
    if name == "a user created event":
        return Message(
            contents=json.dumps({
                "type": "user.created",
                "user_id": "123",
            }).encode("utf-8"),
            metadata={"contentType": "application/json"},
            content_type="application/json",
        )
    raise ValueError(f"Unknown message: {name}")


def test_provider() -> None:
    (
        Verifier("user-event-provider")
        .add_source(Path(__file__).parent / "pacts")  # (3)
        .message_handler(produce_message)
        .verify()
    )
```

1.  `name` is the interaction description from the consumer test, for example `"a user created event"`.

2.  `metadata` holds the details Pact sends when it asks for the message. `metadata["providerStates"]` lists the provider states. For a synchronous message, `metadata["request"]` holds the consumer's request. The metadata recorded with `with_metadata` on an asynchronous message is not included.

3.  `add_source` adds the Pact files to verify. A local directory is shown here, which must be the one the consumer test wrote to. To fetch them from a Pact Broker, use `broker_source` as described in [Verifying from a Pact Broker](provider.md#verifying-from-a-pact-broker).

The function returns a [`Message`][pact.types.Message], which is a `TypedDict` with three keys:

-   `contents`: the message body, as `bytes`.
-   `metadata`: a dictionary of metadata associated with the message, or `None`.
-   `content_type`: the MIME type of the contents, such as `"application/json"`, or `None`.

A plain dictionary with the same keys is also accepted.

### Map Message Names

`message_handler` can also take a dictionary whose keys are interaction descriptions. Each value can be a producer function, a `Message` dictionary, or raw `bytes`. A producer function in this mapping does not need the `name` argument, because the key already identifies the message:

```python
import json
from pathlib import Path
from typing import Any

from pact import Verifier
from pact.types import Message


def user_created_event(metadata: dict[str, Any] | None) -> Message:
    return Message(
        contents=b'{"type": "user.created", "user_id": "123"}',
        metadata=None,
        content_type="application/json",
    )


def upload_response(metadata: dict[str, Any]) -> Message:
    request = metadata["request"]["contents"]["content"]  # (1)
    return Message(
        contents=json.dumps({
            "id": "upload-1",
            "message": f"Uploaded {request['filename']}",
        }).encode(),
        metadata=None,
        content_type="application/json",
    )


def test_user_event_provider() -> None:
    (
        Verifier("user-event-provider")  # (2)
        .add_source(Path(__file__).parent / "pacts")
        .message_handler({"a user created event": user_created_event})
        .verify()
    )


def test_upload_provider() -> None:
    (
        Verifier("upload-provider")
        .add_source(Path(__file__).parent / "pacts")
        .message_handler({"a file upload request": upload_response})
        .verify()
    )
```

1.  For a synchronous message, the producer can build its response from the consumer's request. JSON contents are already decoded.

2.  The verifier only checks Pact files for the named provider, so each provider has its own test.

If verification asks for a message that is not in the dictionary, that interaction fails.

Producer functions may be asynchronous. By default, each call runs on a fresh `asyncio` event loop. Pass another runtime through the `runner` argument, for example `.message_handler(produce_message, runner=trio.run)`.

Provider states declared with `given` in the consumer test are set up in the same way as for HTTP interactions, with [`state_handler`][pact.verifier.Verifier.state_handler]. See [Provider States](provider.md#provider-states).

> [!NOTE]
>
> `message_handler` cannot be combined with a custom message transport added through `add_transport`. Use one or the other.
