// Reports which commit this frontend was deployed from (set by Render), so
// the deploy job can confirm the new version is live.
export const dynamic = 'force-dynamic';

export function GET() {
  return Response.json({ commit: process.env.RENDER_GIT_COMMIT || null });
}
