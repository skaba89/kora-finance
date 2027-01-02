import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { fr } from "@/lib/i18n/fr";

import { PhotoPicker } from "./photo-picker";

const t = fr.offline;
const file = (name: string, type = "image/jpeg", size = 2048) => new File([new Uint8Array(size)], name, { type });

function choose(files: File[]) {
  const input = document.querySelector('input[type="file"]') as HTMLInputElement;
  fireEvent.change(input, { target: { files } });
}

describe("photos de la pièce prises hors connexion (2g3b)", () => {
  it("photos acceptées ajoutées ; format refusé et plafond nommés", async () => {
    const onChange = vi.fn();
    render(<PhotoPicker photos={[]} onChange={onChange} alreadyStored={3} labels={t} locale="fr" />);
    choose([file("recu.jpg"), file("note.txt", "text/plain"), file("bon.png", "image/png"), file("trop.jpg")]);
    await waitFor(() => expect(onChange).toHaveBeenCalled());
    expect((onChange.mock.calls[0]?.[0] as File[]).map((f) => f.name)).toEqual(["recu.jpg", "bon.png"]);
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("« note.txt » : format non accepté");
    expect(alert).toHaveTextContent("« trop.jpg » : 5 photos au plus par saisie.");
  });

  it("fichier vide refusé ; aucun fichier choisi : rien ne change", async () => {
    const onChange = vi.fn();
    render(<PhotoPicker photos={[]} onChange={onChange} alreadyStored={0} labels={t} locale="fr" />);
    choose([]);
    expect(onChange).not.toHaveBeenCalled();
    choose([file("vide.jpg", "image/jpeg", 0)]);
    expect(await screen.findByRole("alert")).toHaveTextContent("« vide.jpg » : fichier vide ou trop lourd");
    expect(onChange).toHaveBeenCalledWith([]);
  });

  it("photos choisies listées avec leur taille, retrait d'une seule", () => {
    const onChange = vi.fn();
    const photos = [file("a.jpg", "image/jpeg", 2048), file("b.jpg", "image/jpeg", 512)];
    render(<PhotoPicker photos={photos} onChange={onChange} alreadyStored={0} labels={t} locale="fr" />);
    const list = screen.getByRole("list", { name: t.photosSelected });
    expect(list).toHaveTextContent("a.jpg");
    expect(list).toHaveTextContent("2 Ko");
    expect(list).toHaveTextContent("512 o");
    fireEvent.click(screen.getAllByRole("button", { name: t.photoRemove })[0]!);
    expect(onChange).toHaveBeenCalledWith([photos[1]]);
  });
});
