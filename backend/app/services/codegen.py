import json


def generate(url, runs):
    q = json.dumps
    lines = ["import { test, expect } from '@playwright/test';", ""]
    for view, steps in runs.items():
        w, h = map(int, view.split("x"))
        lines.extend(
            [
                f"test('{view}', async ({{ page }}) => {{",
                f"  await page.setViewportSize({{width:{w}, height:{h}}});",
                f"  await page.goto({q(url)});",
            ]
        )
        for i, s in enumerate(steps):
            if s.action == "wait_for_network_idle":
                lines.append("  await page.waitForLoadState('networkidle');")
                continue
            locator = (
                f"page.getByRole({q(s.role)}, {{name:{q(s.name)}, exact:true}})"
                if s.role
                else f"page.getByLabel({q(s.name)}, {{exact:true}})"
            )
            if s.testid:
                fallback = f"page.getByTestId({q(s.testid)})"
                locator = (
                    f"await {locator}.count() === 1 ? {locator} : {fallback}"
                    if s.name
                    else fallback
                )
            lines.append(f"  const target{i} = {locator};")
            value = f"process.env[{q(s.secret)}]!" if s.secret else q(s.value)
            call = {
                "click": f"target{i}.click()",
                "select": f"target{i}.selectOption({value})",
                "fill": f"target{i}.fill({value})",
                "assert_visible": f"expect(target{i}).toBeVisible()",
            }[s.action]
            lines.append(f"  await {call};")
        lines.append("});\n")
    return "\n".join(lines)
