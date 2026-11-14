// Copie du snapshot du build dans dist/data/snapshot.json, lue par l'îlot de S2 (§11.2).
import type { APIRoute } from 'astro';
import { loadSnapshot } from '../../lib/data';

export const GET: APIRoute = () =>
  new Response(JSON.stringify(loadSnapshot().snapshot), {
    headers: { 'Content-Type': 'application/json; charset=utf-8' },
  });
