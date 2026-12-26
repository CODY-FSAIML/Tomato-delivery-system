// The guided session fixture exists only on the private loopback runner.
export const local = globalThis.location?.origin === "http://127.0.0.1:4180";
