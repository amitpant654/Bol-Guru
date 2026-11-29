import { expect, test } from "@playwright/test";
import { fillChildLogin, signInAsChild } from "./helpers";

test("child profile chapters render as a carousel", async ({ page }) => {
  await page.goto("/signup");
  await page.getByLabel("Email").fill(`carousel-${Date.now()}@example.test`);
  await page.getByLabel(/Password/).fill("e2e-password-123");
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByRole("button", { name: "I agree" }).click();
  await page.getByRole("link", { name: "Add a child" }).click();
  await page.getByLabel("Display name (synthetic)").fill("Carousel Check (synthetic)");
  await page.getByLabel("Class").selectOption("6");
  await page.getByRole("checkbox", { name: "English" }).check();
  await page.getByLabel("Science").check();
  await page.getByLabel("Preferred language").selectOption("en-IN");
  await fillChildLogin(page);
  await page.getByRole("button", { name: "Create profile" }).click();
  await signInAsChild(page);

  const track = page.getByRole("list", { name: "Chapters" });
  await expect(track).toBeVisible();
  await expect(track.locator(".carousel-slide")).toHaveCount(3);
  await expect(page.getByRole("button", { name: "Previous slide" })).toBeDisabled();

  await page.getByRole("button", { name: "Next slide" }).click();
  await expect(page.getByRole("button", { name: "Show The Unlikely Best Friends" })).toHaveAttribute(
    "aria-current",
    "true",
  );

  // A link on an off-screen slide still scrolls into view and works.
  await page.getByRole("link", { name: /Learn: Past-time words/ }).click();
  await expect(page.getByRole("heading", { name: "Lesson" })).toBeVisible();
});