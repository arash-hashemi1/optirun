import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { LogPanel } from "./LogPanel";

const mocks = vi.hoisted(() => ({ fetchEventSource: vi.fn() }));
vi.mock("@microsoft/fetch-event-source", () => ({
  fetchEventSource: mocks.fetchEventSource,
}));

describe("LogPanel", () => {
  beforeEach(() => mocks.fetchEventSource.mockReset());

  it("renders events delivered by the authenticated event stream", async () => {
    render(<LogPanel token="session-token" runId="run-1" />);
    await waitFor(() => expect(mocks.fetchEventSource).toHaveBeenCalledOnce());
    const options = mocks.fetchEventSource.mock.calls[0][1] as {
      headers: Record<string, string>;
      onmessage: (message: { event: string; data: string }) => void;
    };
    expect(options.headers.Authorization).toBe("Bearer session-token");
    options.onmessage({
      event: "log",
      data: JSON.stringify({
        step: "run_trials",
        message: "Running trial 1",
        level: "INFO",
      }),
    });
    expect(await screen.findByText("Running trial 1")).toBeInTheDocument();
    expect(screen.getByText("run_trials")).toBeInTheDocument();
  });
});
