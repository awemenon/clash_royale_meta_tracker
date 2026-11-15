// Site v1 statique (ARCHITECTURE §11.2, D55) : aucun serveur, sortie dans dist/.
import { defineConfig } from 'astro/config';

export default defineConfig({
  output: 'static',
  trailingSlash: 'ignore',
  build: { format: 'directory' },
  // Aucune intégration ni traceur : HTML statique, un îlot TypeScript pour S2.
  devToolbar: { enabled: false },
});
