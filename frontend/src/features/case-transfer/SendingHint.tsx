import { SlowHint } from "../../components/states";

const TEXT =
  "The file is being sent. With a slow connection this can take several minutes. Keep this page open.";

/** For every request with the file in it. */
export const SendingHint = () => <SlowHint>{TEXT}</SlowHint>;
