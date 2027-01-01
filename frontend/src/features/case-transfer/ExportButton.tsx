import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { Dialog } from "../../components/Dialog";
import { SlowHint, errorMessage } from "../../components/states";
import { requestFile } from "../../lib/api";
import { countOf } from "../../lib/formats";
import { useProject } from "../../lib/projects";
import { useBusy } from "../../lib/useBusy";
import { casesUrl } from "../cases/api";
import { countChosen, searchQuery, type Filters } from "../cases/filters";
import { SeparatorField, usualSeparator } from "./SeparatorField";
import { saveFile } from "./files";

interface Props {
  filters: Filters;
  /** How many cases the list has, once that is known. */
  total: number | undefined;
}

/** Saves the cases of the list, with its filters, as a file. */
export function ExportButton(props: Props) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className="button" onClick={() => setOpen(true)}>
        Export
      </button>
      {open && <ExportDialog {...props} onClose={() => setOpen(false)} />}
    </>
  );
}

const FORMATS = { csv: "CSV", json: "JSON" };
type Format = keyof typeof FORMATS;

function ExportDialog({ filters, total, onClose }: Props & { onClose: () => void }) {
  const project = useProject();
  const run = useBusy();
  const [separator, setSeparator] = useState(usualSeparator);
  const save = useMutation({
    mutationFn: async (format: Format) => {
      const query = searchQuery(filters, format === "csv" ? { format, separator } : { format });
      const file = await requestFile(`${casesUrl(project)}/export?${query.toString()}`);
      saveFile(`${project.slug}-test-cases.${format}`, file);
    },
  });
  const isFiltered = filters.q !== "" || countChosen(filters) > 0;
  const which = `${filters.archived ? " in the archive" : ""}${isFiltered ? " that match the filters" : ""}`;
  return (
    <Dialog title="Export test cases" onClose={onClose}>
      {total === 0 ? (
        <p>No cases match, so there is nothing to export.</p>
      ) : (
        <>
          <p>
            {total === undefined ? "All test cases" : countOf(total, "test case")}
            {which}, with their steps and tags.
          </p>
          <p className="hint">
            CSV opens in a spreadsheet. Both can be imported again. Older versions and reviews are
            not in the file.
          </p>
          <SeparatorField value={separator} onChange={setSeparator} purpose="Only for CSV files." />
          <div role="status">
            {save.isPending && <p>Preparing the export</p>}
            {save.isSuccess && <p>The file was downloaded.</p>}
          </div>
          {save.isPending && <SlowHint />}
          {save.isError && (
            <p className="form-error" role="alert">
              {errorMessage(save.error)}
            </p>
          )}
        </>
      )}
      <div className="actions">
        <button type="button" className="button" onClick={onClose}>
          Close
        </button>
        {total !== 0 &&
          (["csv", "json"] as const).map((format) => (
            <button
              key={format}
              type="button"
              className="button primary"
              aria-disabled={save.isPending}
              onClick={() => run(() => save.mutateAsync(format))}
            >
              {save.isError && save.variables === format
                ? `Try ${FORMATS[format]} again`
                : `Download ${FORMATS[format]}`}
            </button>
          ))}
      </div>
    </Dialog>
  );
}
