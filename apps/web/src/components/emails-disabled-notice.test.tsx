import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { EmailsDisabledNotice } from "./emails-disabled-notice";
import { emailsEnabled } from "@/lib/emails";

// L'état des emails dépend de la configuration de l'installation : mocké par test.
vi.mock("@/lib/emails", () => ({ emailsEnabled: vi.fn() }));

const mock = vi.mocked(emailsEnabled);

describe("EmailsDisabledNotice (installation sans envoi d'emails)", () => {
  beforeEach(() => {
    mock.mockReset();
  });

  it("n'affiche rien quand l'installation envoie réellement des emails", async () => {
    mock.mockResolvedValue(true);
    const { container } = render(await EmailsDisabledNotice({ message: "Emails désactivés" }));
    expect(container).toBeEmptyDOMElement();
  });

  it("affiche une note accessible quand aucun email ne part", async () => {
    mock.mockResolvedValue(false);
    render(
      await EmailsDisabledNotice({ message: "Les emails sont désactivés sur cette installation." }),
    );
    expect(screen.getByRole("note")).toHaveTextContent(
      "Les emails sont désactivés sur cette installation.",
    );
  });
});
