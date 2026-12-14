"use client";

import { TeamsBoard } from "@/components/Organic/TeamsBoard";
import { employeeTeams } from "@/services/api";

/** Every organic team of the soldier's מכלול, to look at (D60): published
 *  shifts, who is home and who is away. The server leaves out why, what is
 *  only a draft, and what a colleague merely prefers. */
export function ComplexTeams() {
  return (
    <section className="employee-panel employee-board">
      <h2>הצוותים במכלול</h2>
      <p className="employee-note">לצפייה בלבד: משמרות שפורסמו, ומי בבית או לא זמין/ה בכל יום.</p>
      <TeamsBoard read={employeeTeams} />
    </section>
  );
}
