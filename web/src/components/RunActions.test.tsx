import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { Run } from "../api/client";
import { RunActions } from "./RunActions";

const completedRun = { id: "run-1", status: "succeeded" } as Run;

describe("RunActions", () => {
  it("hides edit and cancel actions for finished runs", () => {
    render(
      <RunActions run={completedRun} onEdit={vi.fn()} onCancel={vi.fn()} />,
    );
    expect(
      screen.queryByRole("button", { name: "Edit run" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Cancel run" }),
    ).not.toBeInTheDocument();
  });
});
