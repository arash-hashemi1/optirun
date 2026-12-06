import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { RunForm } from "./RunForm";

const draftCostMock = vi.hoisted(() => vi.fn());
vi.mock("../api/client", async (importOriginal) => {
  const original = await importOriginal<typeof import("../api/client")>();
  return { ...original, draftCost: draftCostMock };
});

describe("agent draft approval", () => {
  it("inserts the draft only after approval", async () => {
    draftCostMock.mockResolvedValue({
      code: 'def cost(signals): return float(signals["speed"][-1])',
      explanation: "Minimizes final speed error.",
      cited_sections: ["Metrics"],
    });
    render(<RunForm token="jwt" onSubmit={vi.fn()} onCancel={vi.fn()} />);
    fireEvent.change(screen.getByLabelText("Goal"), {
      target: { value: "Reduce speed error" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Draft with agent" }));

    await screen.findByText("Agent draft");
    expect(
      screen.queryByLabelText("Python cost function"),
    ).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Approve and insert" }));

    await waitFor(() => {
      expect(screen.getByLabelText("Python cost function")).toHaveValue(
        'def cost(signals): return float(signals["speed"][-1])',
      );
    });
  });
});
