declare const __DEV__: boolean | undefined;
declare const process: { env?: Record<string, string | undefined> } | undefined;

declare module 'node:test' {
  function test(name: string, fn: () => void | Promise<void>): void;
  export default test;
}

declare module 'node:assert/strict' {
  function ok(value: unknown, message?: string): asserts value;
  function equal<T>(actual: unknown, expected: T, message?: string): asserts actual is T;
  function deepEqual(actual: unknown, expected: unknown, message?: string): void;
  function rejects(
    block: () => Promise<unknown>,
    error?: (err: unknown) => boolean
  ): Promise<void>;
  function throws(block: () => unknown, error?: (err: unknown) => boolean): void;
  function doesNotThrow(block: () => unknown): void;

  const assert: {
    ok: typeof ok;
    equal: typeof equal;
    deepEqual: typeof deepEqual;
    rejects: typeof rejects;
    throws: typeof throws;
    doesNotThrow: typeof doesNotThrow;
  };
  export default assert;
}
