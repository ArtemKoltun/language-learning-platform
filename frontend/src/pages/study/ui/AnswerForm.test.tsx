import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { AnswerForm } from "./AnswerForm";

afterEach(cleanup);

test("Enter during Japanese composition leaves the answer for review", () => {
  const submit = vi.fn();
  render(<AnswerForm busy={false} error={false} submit={submit} />);
  const input = screen.getByRole<HTMLInputElement>("textbox", {
    name: "Ответ на японском",
  });
  const form = input.form;
  expect(form).not.toBeNull();
  if (!form) throw new Error("Missing answer form");

  fireEvent.compositionStart(input);
  fireEvent.change(input, { target: { value: "鞄" } });
  expect(fireEvent.keyDown(input, { key: "Enter", isComposing: true })).toBe(
    false,
  );
  fireEvent.submit(form);
  expect(submit).not.toHaveBeenCalled();

  fireEvent.compositionEnd(input);
  fireEvent.submit(form);
  expect(submit).toHaveBeenCalledWith({ action: "answer", answer: "鞄" });
});
