import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

import { identity } from "../src/api/identity";

// jsdom scrolls and plays nothing, and knows the dialog element without its methods.
window.scrollTo = () => undefined;
HTMLMediaElement.prototype.play = () => Promise.resolve();
HTMLDialogElement.prototype.showModal = function showModal() {
  this.open = true;
};
HTMLDialogElement.prototype.close = function close() {
  if (!this.open) return;
  this.open = false;
  queueMicrotask(() => this.dispatchEvent(new Event("close"))); // like a browser, which tells of it afterwards
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  identity.save("", "");
  localStorage.clear();
  sessionStorage.clear();
});
