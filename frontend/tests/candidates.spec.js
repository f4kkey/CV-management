import { test, expect } from '@playwright/test';

const profile = {
  schema_version: '1.0',
  personal_information: { full_name: 'Ada Lovelace', emails: ['ada@example.test'], phones: [], location: 'London', linkedin_url: null, portfolio_url: null },
  summary: 'Analytical engineer', skills: [{ raw_name: 'Python', normalized_name: null }],
  work_experience: [], education: [], projects: [], certifications: [], languages: [], awards: [], extraction_warnings: [],
};
const candidate = {
  id: 'candidate-1', full_name: 'Ada Lovelace', primary_email: 'ada@example.test', primary_phone: null,
  location: 'London', current_position: null, total_experience: null, profile, profile_source: 'manual',
  profile_version: 1, archived_at: null, created_at: '2026-01-01T00:00:00Z', updated_at: '2026-01-01T00:00:00Z',
  documents: [], notes: [], tags: [],
};

test('candidate list, detail and profile editing', async ({ page }) => {
  let stored = structuredClone(candidate);
  await page.route('**/api/candidates?*', route => route.fulfill({ json: { items: [{ ...stored, document_count: 0, skills: ['Python'], tags: [] }], page: 1, page_size: 100, total: 1 } }));
  await page.route('**/api/candidates/candidate-1/profile', async route => {
    if (route.request().method() === 'PATCH') {
      const body = route.request().postDataJSON();
      stored = { ...stored, profile: body.profile, full_name: body.profile.personal_information.full_name, profile_version: 2 };
    }
    await route.fulfill({ json: stored });
  });
  await page.route('**/api/candidates/candidate-1/revisions', route => route.fulfill({ json: [] }));
  await page.route('**/api/candidates/candidate-1', route => route.fulfill({ json: stored }));
  await page.goto('/candidates');
  await expect(page.getByRole('heading', { name: 'Candidates' })).toBeVisible();
  await expect(page.getByText('Ada Lovelace')).toBeVisible();
  await page.getByText('Ada Lovelace').click();
  await expect(page.getByRole('heading', { name: 'Ada Lovelace' })).toBeVisible();
  await page.getByRole('button', { name: 'Edit profile' }).click();
  await page.getByLabel('Full name').fill('Augusta Ada King');
  await page.getByRole('button', { name: 'Save profile' }).click();
  await expect(page.getByRole('heading', { name: 'Augusta Ada King' })).toBeVisible();
});
