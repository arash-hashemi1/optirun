import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { RunForm, validateRunForm } from "./RunForm";

describe("run form", () => {
  it("validates ranges and trial count before creating a run", async () => {
    const onSubmit = vi.fn();
    render(<RunForm token="token" onSubmit={onSubmit} onCancel={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Start optimization" }));
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Give this run a name.",
    );

    fireEvent.change(screen.getByLabelText("Run name"), {
      target: { value: "Hill response" },
    });
    fireEvent.change(screen.getByRole("textbox", { name: "KP range" }), {
      target: { value: "2, 1" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Start optimization" }));
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Kp needs two increasing",
    );
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("accepts only a whole trial count in range", () => {
    expect(
      validateRunForm({
        name: "run",
        scenario: "step",
        kp: "0, 1",
        ki: "0, 1",
        kd: "0, 1",
        trials: "1.5",
      }),
    ).toContain("whole number");
  });
});
