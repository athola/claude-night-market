---
module: poll-state-machines
category: rust-review
dependencies: [Read, Grep]
estimated_tokens: 750
tags: [poll, state-machine, mem-replace, poisoned, waker, libp2p]
---

# Poll State Machines

Hand-written `poll` code often keeps state that exists only to satisfy
the borrow checker, or to keep a wake contract the driver already
keeps. This dimension flags two such shapes, found while reviewing a
libp2p `ConnectionHandler` (#1303). `native-type-modeling.md` covers
flags and type-state. This module covers the placeholder variant and
the stored waker.

## Detection Signals

`analyze_poll_state_machines` flags Pattern 1 for a `mem::replace` or
`mem::take` scrutinee when the placeholder's arm only panics and every
write to the slot puts back a binding an arm took out. Read each hit
against "When legitimate" below. The `x.replace(E::Poisoned)` method form
of Pattern 1 is not matched, so look for it by hand. Pattern 2 stays
manual, because whether a waker is dead depends on the driver's source.

1. **Take-and-put-back**: a `match` on `mem::replace(x, E::Poisoned)`,
   `x.replace(E::Poisoned)` (`Option::replace`), or `mem::take(x)`,
   where the placeholder is named `Poisoned`, `Invalid`, `Taken`, or
   `Empty` and its only arm is `unreachable!` or `panic!`. Flag it when
   every arm that rebuilds the state writes the same binding back
   unchanged.
2. **Stored waker**: a `waker: Option<Waker>` field set from
   `cx.waker()` in `poll` and woken only in a callback the same driver
   calls synchronously: `on_connection_handler_event` on a
   `NetworkBehaviour` or `on_behaviour_event` on a
   `ConnectionHandler`.

## Pattern 1: Placeholder Variant for Take-and-Put-Back

```rust
// Flag: every variant owns the same stream; only the phase changes
enum ReadState { Reading(Substream), Closing(Substream), Poisoned }

match std::mem::replace(held, ReadState::Poisoned) {
    ReadState::Reading(mut stream) => match stream.poll_next_unpin(cx) {
        Poll::Ready(Some(Ok(message))) => {
            *held = ReadState::Reading(stream);
            return Poll::Ready(message);
        }
        Poll::Ready(Some(Err(_)) | None) => *held = ReadState::Closing(stream),
        Poll::Pending => *held = ReadState::Reading(stream),
    },
    ReadState::Closing(mut stream) => { /* ... */ *held = ReadState::Closing(stream); }
    ReadState::Poisoned => unreachable!(),
}
```

`mem::replace` moves a new value into `*dest` and returns the old one,
which is how code moves a value out from behind `&mut`. Here nothing
needs to move. The `Poisoned` variant fills the slot while the stream
is out, every arm writes the stream back, and `unreachable!()` covers a
state that should never exist.

Fix: make the shared resource a struct field and keep the phase as a
field. Use a `bool` for two phases and a payload-free enum for more.
When there are several flags, follow `native-type-modeling.md`. Poll
through `&mut`:

```rust
struct Inbound { stream: Substream, closing: bool }

if !held.closing {
    match held.stream.poll_next_unpin(cx) {
        Poll::Ready(Some(Ok(message))) => return Poll::Ready(message),
        Poll::Ready(Some(Err(_)) | None) => held.closing = true,
        Poll::Pending => return Poll::Pending,
    }
}
// then poll_close_unpin(cx) on the same field while `closing`
```

The issue that added this check (#1303) reports that in the reviewed
handler this removed 56 lines, added 40, and removed one panic path,
with no change in behavior.

### When legitimate

- The variants own different data and each arm consumes what it took
  out (`Hello(config)` becomes `Sent(encode(config))`).
- An arm writes the value back on `Pending` but transforms it on
  `Ready`, like multistream-select's `Expecting { io, .. }` becoming
  `Completed { io: io.into_inner() }`. One arm like this, or one arm
  that consumes its data (mplex's header becoming a frame), means the
  move is needed for the whole `match`.
- A transition hands a value to a new owner, such as a queued message
  moved into `start_send`. Flag only the part that shares a resource.
  The first state below becomes the second, and `pending.take()` keeps
  the move where the message changes owner:

  ```text
  Negotiating | Idle(stream) | Sending(stream, msg) | Flushing(stream) | Poisoned
  Negotiating | Open { stream, pending: Option<Message> }
  ```

## Pattern 2: A Stored `Waker` the Driver Never Needs

```rust
// Flag: a test NetworkBehaviour
fn on_connection_handler_event(&mut self, _: PeerId, _: ConnectionId, event: Event) {
    self.delivered.push_back(event);
    if let Some(waker) = self.waker.take() { waker.wake(); }
}

fn poll(&mut self, cx: &mut Context<'_>) -> Poll<ToSwarm<Event, Never>> {
    match self.delivered.pop_front() {
        Some(event) => Poll::Ready(ToSwarm::GenerateEvent(event)),
        None => { self.waker = Some(cx.waker().clone()); Poll::Pending }
    }
}
```

The `Future::poll` contract says a future that returns `Pending` stores
the waker and wakes it once it can make progress. A driver can make
that unnecessary by polling again on its own. libp2p-swarm does so for
these two callbacks:

- `Swarm::poll_next_event` calls `handle_pool_event`, which calls
  `on_connection_handler_event`, and then `continue`s the loop. The
  next pass calls `behaviour.poll`, unless a handler notification is
  still waiting. In that case the swarm task has registered with that
  connection's channel and is woken when it has room.
- The connection task calls `on_behaviour_event` for a
  `NotifyHandler` command and loops back to poll the connection, which
  polls the handler.

Fix: remove the field and return `Poll::Pending` when the queue is
empty.

### When legitimate

- Input arrives from another task, a channel, a timer, or a method the
  user calls. Keep the waker.
- `on_swarm_event`: `Swarm::dial`, `listen_on`, and
  `add_external_address` call it outside `poll_next_event`, so it is
  not a re-polled callback.
- Another framework, or another libp2p version. The re-poll comes from
  the swarm's code. The trait docs say only that `poll` "may register
  the current task". Confirm the driver source before you remove the
  waker.

## Output Section

```markdown
## Poll State Machines
### Issues Found
- [file:line] `ReadState::Poisoned` fills the slot while `stream` is
  moved out and written back; keep `stream` in a field and the phase
  as a `bool` (take_and_put_back)
- [file:line] `waker` is woken only from `on_connection_handler_event`,
  which the swarm follows with another `poll`; remove it
  (unneeded_waker)
```

## Sources

- [std::mem::replace][replace], [std::mem::take][take],
  [Option::replace][opt-replace], [Future::poll][poll],
  [std::task::Waker][waker] (Rust 1.100.1)
- libp2p-swarm 0.48.0 (used by libp2p 0.57):
  [`poll_next_event`][swarm-poll], [`handle_pool_event`][swarm-pool],
  [connection task loop][swarm-task],
  [`Swarm::dial` calling `on_swarm_event`][swarm-dial],
  [`NetworkBehaviour::poll` docs][behaviour-poll]

[replace]: https://doc.rust-lang.org/std/mem/fn.replace.html
[take]: https://doc.rust-lang.org/std/mem/fn.take.html
[opt-replace]: https://doc.rust-lang.org/std/option/enum.Option.html#method.replace
[poll]: https://doc.rust-lang.org/std/future/trait.Future.html#tymethod.poll
[waker]: https://doc.rust-lang.org/std/task/struct.Waker.html
[swarm-poll]: https://github.com/libp2p/rust-libp2p/blob/7171dce2f90c05ba7892d4ba926abb1881db27c7/swarm/src/lib.rs#L1181-L1260
[swarm-pool]: https://github.com/libp2p/rust-libp2p/blob/7171dce2f90c05ba7892d4ba926abb1881db27c7/swarm/src/lib.rs#L918-L921
[swarm-task]: https://github.com/libp2p/rust-libp2p/blob/7171dce2f90c05ba7892d4ba926abb1881db27c7/swarm/src/connection/pool/task.rs#L179-L187
[swarm-dial]: https://github.com/libp2p/rust-libp2p/blob/7171dce2f90c05ba7892d4ba926abb1881db27c7/swarm/src/lib.rs#L428-L510
[behaviour-poll]: https://github.com/libp2p/rust-libp2p/blob/7171dce2f90c05ba7892d4ba926abb1881db27c7/swarm/src/behaviour.rs#L225-L228

## Exit Criteria

- [ ] Each placeholder `mem::replace`/`Option::replace`/`mem::take`
  match was checked: flagged only when every rebuilding arm writes the
  same binding back unchanged
- [ ] Each stored `Option<Waker>` was traced to every place it is
  woken, and kept unless all of them are a callback the driver follows
  with another `poll`
- [ ] The driver contract was confirmed in the framework source for the
  version in use
