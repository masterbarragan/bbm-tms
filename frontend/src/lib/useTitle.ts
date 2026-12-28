import { useEffect } from "react";

export function useTitle(title: string) {
  useEffect(() => {
    // Going back to a page that redirects leaves that history entry's old title
    // on the browser tab, although the title in the document is right. Setting
    // the same text again is ignored, so empty it first.
    document.title = "";
    document.title = `${title} - BBM TMS`;
  }, [title]);
}
