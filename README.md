# Riskbase

Videogennemgang af projektet: [link til video](https://github.com/user-attachments/assets/77ef59f4-306e-4dd2-8ab8-70fd970710bd)

Riskbase er et værktøj til at screene byggeprojekter og byggegrunde for risici, før man beslutter sig for at købe eller gå videre med dem. Når man vurderer en grund, sidder man typisk med en stak dokumenter: lokalplaner, udbudsmateriale, miljørapporter, geotekniske undersøgelser og så videre. Det tager lang tid at finde de ting, der faktisk betyder noget, og det er let at overse noget.

## Hvordan det hænger sammen

Systemet består af tre dele, som taler sammen.

**Next.js (frontend)** er det interface, brugeren arbejder i. Det er her, man logger ind, opretter projekter og skabeloner, uploader dokumenter og gennemgår resultaterne. Det meste af det, man ser og redigerer, henter webappen direkte fra databasen. Når man starter en AI-screening, sender webappen opgaven videre til serveren. Koden ligger i `apps/web`.

**FastAPI (server)** er en Python-server, der står mellem webappen, databasen og AI-modellen. Den tager imod en screening, henter projektets PDF'er og skabelonens spørgsmål og sender dem til OpenAI. Svaret kommer tilbage i et fast format, som serveren tjekker mod dokumenterne, før det bliver gemt. Det er også her, scoren bliver beregnet. AI-delen er holdt adskilt fra resten, så man kan teste den for sig. Koden ligger i `api`.

**Supabase (database og lagring)** er en relationel Postgres-database. Den indeholder projekter, skabeloner, spørgsmål, fund, scorer og hele historikken over, hvem der har rettet hvad. Supabase står også for login og for at gemme de uploadede PDF'er. Adgangen er styret direkte i databasen med såkaldte row level security-regler, så en bruger kun kan se sin egen organisations data, uanset hvor forespørgslen kommer fra. Databasens opbygning ligger som migrationer i `supabase/migrations`.


## Kør det lokalt

Du skal have bun, uv, Supabase CLI og Docker installeret, plus en OpenAI-nøgle.

```bash
bun install
bun run db:start      # starter Supabase lokalt og opretter databasen
bun run dev           # webappen på http://localhost:3000
bun run api:dev       # API'en på http://127.0.0.1:8000
```

API'en skal have en `.env`-fil. Se `api/.env.example` og [api/README.md](api/README.md) for detaljerne. Der står også mere om opsætningen af webappen i [apps/web/README.md](apps/web/README.md).
