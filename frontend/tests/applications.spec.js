import { test, expect } from '@playwright/test';

const now = '2026-11-23T00:00:00Z';
const job = {
  id: 'job-1', title: 'Backend Engineer', department: 'Engineering', description: '',
  location: 'Remote', employment_type: 'full_time', minimum_experience: 2,
  maximum_experience: 5, status: 'open', requirement_count: 1,
  application_count: 0, active_application_count: 0, hired_count: 0, stage_counts: [],
  requirements: [{ id: 'req-1', job_id: 'job-1', category: 'skill', label: 'Python', description: '', required: true, weight: 5, minimum_value: null, target_value: null, evidence_policy: 'profile', position: 0, normalized_weight: 1, created_at: now, updated_at: now }],
  archived_at: null, created_at: now, updated_at: now,
};
const stages = [
  { id: 'review', job_id: job.id, name: 'Application Review', kind: 'active', position: 0, is_initial: true, active: true, application_count: 0, created_at: now, updated_at: now },
  { id: 'screening', job_id: job.id, name: 'Screening', kind: 'active', position: 1, is_initial: false, active: true, application_count: 0, created_at: now, updated_at: now },
  { id: 'offer', job_id: job.id, name: 'Offer', kind: 'offer', position: 2, is_initial: false, active: true, application_count: 0, created_at: now, updated_at: now },
];
const candidate = {
  id: 'candidate-1', full_name: 'Ada Lovelace', primary_email: 'ada@example.test',
  current_position: 'Engineer', location: 'London', documents: [{ id: 'cv-1', filename: 'ada.pdf' }],
};
const application = {
  id: 'application-1', candidate: { id: candidate.id, full_name: candidate.full_name, current_position: candidate.current_position, location: candidate.location },
  job: { id: job.id, title: job.title, status: job.status }, cv_document: { id: 'cv-1', filename: 'ada.pdf' },
  current_stage: { id: 'review', name: 'Application Review', kind: 'active', position: 0, is_initial: true },
  status: 'active', disposition_reason: null, source: 'Referral', manual_priority: 4,
  applied_at: now, stage_changed_at: now, status_changed_at: now, created_at: now, updated_at: now,
};

test('recruiter moves, rejects and reopens an application from the job pipeline', async ({ page }) => {
  let applications = [];
  const history = [];
  await page.route('**/api/jobs?*', route => route.fulfill({ json: { items: [job], page: 1, page_size: 100, total: 1 } }));
  await page.route('**/api/jobs/job-1', route => route.fulfill({ json: job }));
  await page.route('**/api/jobs/job-1/stages', route => route.fulfill({ json: stages.map(stage => ({ ...stage, application_count: applications.filter(item => item.status === 'active' && item.current_stage.id === stage.id).length })) }));
  await page.route('**/api/jobs/job-1/stages/*', async route => {
    const id = route.request().url().split('/').pop();
    const current = stages.find(stage => stage.id === id);
    Object.assign(current, route.request().postDataJSON());
    await route.fulfill({ json: current });
  });
  await page.route('**/api/jobs/job-1/stages/order', async route => {
    const ids = route.request().postDataJSON().stage_ids;
    stages.sort((left, right) => ids.indexOf(left.id) - ids.indexOf(right.id));
    stages.forEach((stage, position) => { stage.position = position; });
    await route.fulfill({ json: stages });
  });
  await page.route(/\/api\/disposition-reasons$/, route => route.fulfill({ json: [
    { id: 'not-qualified', name: 'Required qualifications not met', outcome: 'rejected' },
    { id: 'candidate-withdrew', name: 'Candidate withdrew', outcome: 'withdrawn' },
  ] }));
  await page.route('**/api/jobs/job-1/applications?*', route => {
    const status = new URL(route.request().url()).searchParams.get('status');
    const items = applications.filter(item => item.status === status);
    route.fulfill({ json: { items, page: 1, page_size: 100, total: items.length } });
  });
  await page.route('**/api/candidates?*', route => route.fulfill({ json: { items: [candidate], page: 1, page_size: 10, total: 1 } }));
  await page.route('**/api/candidates/candidate-1', route => route.fulfill({ json: candidate }));
  await page.route('**/api/jobs/job-1/applications', async route => {
    applications = [structuredClone(application)];
    await route.fulfill({ status: 201, json: applications[0] });
  });
  await page.route('**/api/applications/application-1/stage', async route => {
    const next = stages.find(stage => stage.id === route.request().postDataJSON().stage_id);
    history.unshift({ id: 'moved', application_id: application.id, event_type: 'moved', from_stage_id: applications[0].current_stage.id, from_stage_name: applications[0].current_stage.name, to_stage_id: next.id, to_stage_name: next.name, from_status: 'active', to_status: 'active', disposition_reason_id: null, disposition_reason_name: null, note: null, changed_at: now });
    applications[0].current_stage = { id: next.id, name: next.name, kind: next.kind, position: next.position, is_initial: next.is_initial };
    await route.fulfill({ json: applications[0] });
  });
  await page.route('**/api/applications/application-1/reject', async route => {
    applications[0].status = 'rejected';
    applications[0].disposition_reason = { id: 'not-qualified', name: 'Required qualifications not met', outcome: 'rejected' };
    history.unshift({ id: 'rejected', application_id: application.id, event_type: 'rejected', from_stage_id: 'screening', from_stage_name: 'Screening', to_stage_id: 'screening', to_stage_name: 'Screening', from_status: 'active', to_status: 'rejected', disposition_reason_id: 'not-qualified', disposition_reason_name: 'Required qualifications not met', note: null, changed_at: now });
    await route.fulfill({ json: applications[0] });
  });
  await page.route('**/api/applications/application-1/reopen', async route => {
    applications[0].status = 'active';
    applications[0].disposition_reason = null;
    history.unshift({ id: 'reopened', application_id: application.id, event_type: 'reopened', from_stage_id: 'screening', from_stage_name: 'Screening', to_stage_id: 'screening', to_stage_name: 'Screening', from_status: 'rejected', to_status: 'active', disposition_reason_id: 'not-qualified', disposition_reason_name: 'Required qualifications not met', note: route.request().postDataJSON().note, changed_at: now });
    await route.fulfill({ json: applications[0] });
  });
  await page.route('**/api/applications/application-1/history', route => route.fulfill({ json: history }));

  await page.goto('/pipeline?job=job-1');
  await page.getByRole('button', { name: 'Add candidate' }).click();
  await page.getByLabel('Find candidate').fill('Ada');
  await page.getByRole('button', { name: /Ada Lovelace/ }).click();
  await page.getByLabel('CV document').selectOption('cv-1');
  await page.getByRole('button', { name: 'Create application' }).click();
  await expect(page.getByText('ada.pdf')).toBeVisible();

  await page.getByLabel('Move Ada Lovelace').selectOption('screening');
  await page.locator('summary[aria-label="More actions for Ada Lovelace"]').click();
  await page.getByRole('button', { name: 'History' }).click();
  await expect(page.getByText('Application Review to Screening')).toBeVisible();

  await page.getByRole('button', { name: 'Reject' }).click();
  await page.getByRole('button', { name: 'Confirm' }).click();
  await page.getByRole('tab', { name: /Rejected/ }).click();
  await expect(page.getByText('Required qualifications not met')).toBeVisible();
  await page.getByRole('button', { name: 'Reopen' }).click();
  await page.getByLabel('Note (required)').fill('Candidate reconsidered');
  await page.getByRole('button', { name: 'Confirm' }).click();
  await page.getByRole('tab', { name: /Active/ }).click();
  await expect(page.getByText('ada.pdf')).toBeVisible();

  await page.getByRole('button', { name: 'Configure stages' }).click();
  const screeningSettings = page.locator('.stage-settings-list > div').filter({ hasText: 'Screening' });
  await screeningSettings.getByRole('button', { name: 'Rename' }).click();
  await page.getByLabel('Rename Screening').fill('Recruiter Screen');
  await page.getByRole('button', { name: 'Save' }).click();
  await expect(page.getByText('Recruiter Screen', { exact: true }).first()).toBeVisible();
  await page.getByRole('button', { name: 'Move Recruiter Screen right' }).click();
  await expect(page.locator('.pipeline-column').nth(2).locator('header')).toContainText('Recruiter Screen');

  const move = page.getByLabel('Move Ada Lovelace');
  await move.focus();
  await move.press('Home');
  await expect(move).toHaveValue('review');
  await page.screenshot({ path: 'test-results/pipeline-desktop.png', fullPage: true });

  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.locator('.pipeline-board')).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: 'test-results/pipeline-mobile.png', fullPage: true });
});
