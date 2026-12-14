/** Keep the working frame open until both saving and the return request succeed. */
export function workingExit(effects: {
  flush: () => Promise<void>;
  leave: () => Promise<void>;
  onError: (error: unknown) => void;
}): () => Promise<void> {
  let pending: Promise<void> | undefined;
  return () => {
    pending ??= (async () => {
      try {
        await effects.flush();
        await effects.leave();
      } catch (error) {
        effects.onError(error);
      }
    })().finally(() => { pending = undefined; });
    return pending;
  };
}
