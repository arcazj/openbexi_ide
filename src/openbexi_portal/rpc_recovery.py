"""Preserve a completed simulator RPC error without its process-local lock."""

import copyreg

from grpc._channel import _InactiveRpcError, _RPCState


def restore_error(initial, trailing, code, details, debug, response, attributes):
    state = _RPCState((), initial, trailing, code, details)
    state.debug_error_string = debug
    state.response = response
    error = _InactiveRpcError(state)
    vars(error).update(attributes)
    return error


def reduce_error(error):
    state = error._state
    with state.condition:
        if state.due or state.code is None:
            raise TypeError("Cannot checkpoint an unfinished RPC")
        return restore_error, (
            state.initial_metadata,
            state.trailing_metadata,
            state.code,
            state.details,
            state.debug_error_string,
            state.response,
            {k: v for k, v in vars(error).items() if k != "_state"},
        )


def register():
    # The pinned driver raises DriverException from a finished grpc error.
    # Never register a reducer for locks, channels, or in-flight RPCs.
    copyreg.pickle(_InactiveRpcError, reduce_error)
