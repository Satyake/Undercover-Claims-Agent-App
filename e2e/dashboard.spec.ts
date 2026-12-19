import { expect, test } from "@playwright/test";

test("the dashboard asks a signed-out visitor to sign in", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("form", { name: "Sign in" })).toBeVisible();
});

test("the API refuses a request with neither the key nor a sign-in", async ({ request }) => {
  const response = await request.get("http://127.0.0.1:8000/api/claims");
  expect(response.status()).toBe(401);
});

test("the health check is open", async ({ request }) => {
  const response = await request.get("http://127.0.0.1:8000/api/health");
  expect(response.status()).toBe(200);
});
