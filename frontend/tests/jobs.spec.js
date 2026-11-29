import { test, expect } from '@playwright/test';

const now = '2026-11-23T00:00:00Z';
const job = {
  id: 'job-1', title: 'Backend Engineer', department: 'Engineering', description: '',
  location: 'Remote', employment_type: 'full_time', minimum_experience: 2,
  maximum_experience: 5, status: 'draft', requirement_count: 0,
  application_count: 0, active_application_count: 0, hired_count: 0, stage_counts: [],
  requirements: [], archived_at: null, created_at: now, updated_at: now,
};

test('job creation, editing, requirements and opening', async ({ page }) => {
  let stored = structuredClone(job);
  await page.route('**/api/jobs?*', route => route.fulfill({ json: { items: [stored], page: 1, page_size: 25, total: 1 } }));
  await page.route('**/api/jobs/job-1', async route => {
    if (route.request().method() === 'PATCH') stored = { ...stored, ...route.request().postDataJSON() };
    await route.fulfill({ json: stored });
  });
  await page.route('**/api/jobs/job-1/requirements', async route => {
    const body = route.request().postDataJSON();
    const requirement = { ...body, id: 'requirement-1', job_id: 'job-1', normalized_weight: 1, created_at: now, updated_at: now };
    stored = { ...stored, requirement_count: 1, requirements: [requirement] };
    await route.fulfill({ status: 201, json: requirement });
  });
  await page.route('**/api/jobs/job-1/applications?*', route => route.fulfill({ json: { items: [], page: 1, page_size: 100, total: 0 } }));
  await page.route('**/api/jobs/job-1/stages', route => route.fulfill({ json: [] }));
  await page.route('**/api/disposition-reasons', route => route.fulfill({ json: [] }));
  await page.route('**/api/jobs/job-1/requirements/requirement-1', async route => {
    const body = route.request().postDataJSON();
    expect(Object.keys(body).sort()).toEqual(['category', 'description', 'evidence_policy', 'label', 'minimum_value', 'position', 'required', 'target_value', 'weight']);
    stored.requirements[0] = { ...stored.requirements[0], ...body };
    await route.fulfill({ json: stored.requirements[0] });
  });
  await page.route('**/api/jobs/job-1/open', route => { stored = { ...stored, status: 'open' }; route.fulfill({ json: stored }); });

  await page.goto('/jobs');
  await expect(page.getByRole('heading', { name: 'Jobs' })).toBeVisible();
  await page.getByText('Backend Engineer').click();
  await expect(page.getByRole('heading', { name: 'Backend Engineer' })).toBeVisible();
  await page.getByRole('tab', { name: /Requirements/ }).click();
  await page.getByRole('button', { name: 'Add requirement' }).click();
  await page.getByLabel('Label').fill('Python');
  await page.getByRole('button', { name: 'Save requirement' }).click();
  await expect(page.getByRole('heading', { name: 'Python' })).toBeVisible();
  await page.getByRole('button', { name: 'Edit' }).click();
  await page.locator('.requirement-form').getByLabel('Description').fill('Production Python');
  await page.getByRole('button', { name: 'Save requirement' }).click();
  await page.getByRole('button', { name: 'Open job' }).click();
  await expect(page.getByText('open', { exact: true })).toBeVisible();
});

test('Import CV navigation opens the extraction workspace from Jobs', async ({ page }) => {
  await page.route('**/api/jobs?*', route => route.fulfill({ json: { items: [], page: 1, page_size: 25, total: 0 } }));
  await page.route('**/api/health', route => route.fulfill({ json: { status: 'ok' } }));
  await page.route('**/api/extractions', route => route.fulfill({ json: [] }));

  await page.goto('/jobs');
  await page.getByRole('link', { name: 'Import CV' }).click();

  await expect(page).toHaveURL(/\/extract$/);
  await expect(page.getByRole('heading', { name: 'Import CV' })).toBeVisible();
});
