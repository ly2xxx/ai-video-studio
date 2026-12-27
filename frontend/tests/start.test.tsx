import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test } from "vitest";

import type { RunPage } from "../src/api/schema";
import { expectNoAccessFault, fakeStudio, makeView, open, refusal, RUN } from "./studio";

const VIEW = `GET /runs/${RUN}`;

describe("a new film", () => {
  test("is sent with its files, models and choice, and then shown", async () => {
    const user = userEvent.setup();
    const studio = fakeStudio({
      "POST /runs": makeView("created").run,
      [VIEW]: makeView("created", { script: null, policy: null }),
    });
    const { container, router } = open("/");
    await screen.findByRole("option", { name: "LiteLLM proxy" });
    await expectNoAccessFault();
    await user.type(screen.getByLabelText("What should the film tell?"), "Snails");
    await user.selectOptions(screen.getByLabelText("Who makes the clips"), "proxy");
    await user.click(screen.getByLabelText("Skip script approval"));

    await user.click(screen.getByRole("button", { name: "Start the film" }));
    expect(screen.getByText("Choose at least one file.")).toBeTruthy();
    expect(studio.sent("POST", "/runs")).toHaveLength(0);

    const [files] = container.querySelectorAll<HTMLInputElement>("input[type=file]");
    if (!files) throw new Error("there is no way to choose a file");
    await user.upload(files, [new File(["Snails like rain."], "snails.md")]);
    expect(within(screen.getByRole("list", { name: "Chosen files" })).getByText("snails.md")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Start the film" }));

    await waitFor(() => expect(router.state.location.pathname).toBe(`/runs/${RUN}`));
    const form = studio.sent("POST", "/runs")[0]?.body as FormData;
    expect(form.get("brief")).toBe("Snails");
    expect(form.get("video_profile")).toBe("proxy");
    expect(form.get("auto_approve_script")).toBe("true");
    expect((form.get("files") as File).name).toBe("snails.md");
  });

  test("keeps what was written when the studio refuses", async () => {
    const user = userEvent.setup();
    fakeStudio({ "POST /runs": refusal(422, "unreadable_source", "snails.pdf can't be read") });
    const { container } = open("/");
    await screen.findByRole("option", { name: "LiteLLM proxy" });
    const brief = screen.getByLabelText<HTMLTextAreaElement>("What should the film tell?");
    await user.type(brief, "Snails");
    const [files] = container.querySelectorAll<HTMLInputElement>("input[type=file]");
    if (!files) throw new Error("there is no way to choose a file");
    await user.upload(files, [new File(["x"], "snails.pdf")]);
    await user.click(screen.getByRole("button", { name: "Start the film" }));
    expect((await screen.findByRole("alert")).textContent).toContain("Snails.pdf can't be read.");
    expect(brief.value).toBe("Snails");
  });

  test("takes a dropped folder as far as it can be read, beside what was chosen meanwhile", async () => {
    const user = userEvent.setup();
    fakeStudio({});
    const { container } = open("/");
    let opened: FileCallback | undefined;
    const slow = { isFile: true, fullPath: "/notes/slow.md", file: (done: FileCallback) => (opened = done) };
    const secret = {
      isFile: true,
      fullPath: "/notes/secret.md",
      file: (_: FileCallback, failed: ErrorCallback) => failed(new DOMException("no", "NotReadableError")),
    };
    const items = [slow, secret].map((entry) => ({ webkitGetAsEntry: () => entry }));
    fireEvent.drop(screen.getByRole("group", { name: "What it is based on" }), { dataTransfer: { items } });
    const [files] = container.querySelectorAll<HTMLInputElement>("input[type=file]");
    if (!files) throw new Error("there is no way to choose a file");
    await user.upload(files, [new File(["x"], "brief.md")]);
    await act(async () => opened?.(new File(["x"], "slow.md")));
    expect(await screen.findByText("notes/slow.md")).toBeTruthy();
    expect(screen.getByText("brief.md")).toBeTruthy();
    expect(screen.getByText("notes/secret.md").parentElement?.textContent).toContain("it can't be read");
  });

  test("stands beside the films there are", async () => {
    fakeStudio({ "GET /runs": { runs: [makeView("human_takeover").run] } satisfies RunPage });
    open("/");
    const film = await screen.findByRole("link", { name: "Why do snails like rain?" });
    expect(film.getAttribute("href")).toBe(`/runs/${RUN}`);
    expect(screen.getByText("Needs a person")).toBeTruthy();
  });
});
