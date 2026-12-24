import { expect, it, vi } from "vitest";
import { workingExit } from "./workingExit";

it("keeps the frame open on a failed save and permits a successful retry", async () => {
  const error = new Error("offline");
  const flush = vi.fn().mockRejectedValueOnce(error).mockResolvedValue(undefined);
  const leave = vi.fn().mockResolvedValue(undefined);
  const onError = vi.fn();
  const exit = workingExit({ flush, leave, onError });
  await exit();
  expect(leave).not.toHaveBeenCalled();
  expect(onError).toHaveBeenCalledWith(error);
  await exit();
  expect(leave).toHaveBeenCalledOnce();
});

it("waits for saving and shares a pending exit between repeated clicks", async () => {
  let saved!: () => void;
  const flush = vi.fn(() => new Promise<void>(resolve => { saved = resolve; }));
  const leave = vi.fn().mockResolvedValue(undefined);
  const exit = workingExit({ flush, leave, onError: vi.fn() });
  const first = exit();
  expect(exit()).toBe(first);
  expect(flush).toHaveBeenCalledOnce();
  expect(leave).not.toHaveBeenCalled();
  saved();
  await first;
  expect(leave).toHaveBeenCalledOnce();
});

it("reports a failed parent refresh instead of hiding its rejection", async () => {
  const error = new Error("refresh refused");
  const onError = vi.fn();
  await workingExit({ flush: () => Promise.resolve(), leave: () => Promise.reject(error), onError })();
  expect(onError).toHaveBeenCalledWith(error);
});
