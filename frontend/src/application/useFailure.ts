import { useCallback, useState } from "react";

import { ApiError, errorMessage } from "../infrastructure/http";

/** O aviso de erro da página. Uma sessão expirada leva de volta ao login. */
export function useFailure(onSessionEnd: () => void) {
  const [error, setError] = useState("");
  const clear = useCallback(() => setError(""), []);
  const fail = useCallback(
    (failure: unknown) => {
      if (failure instanceof ApiError && failure.status === 401) onSessionEnd();
      else setError(errorMessage(failure));
    },
    [onSessionEnd],
  );
  return { error, show: setError, clear, fail };
}

export type Failure = ReturnType<typeof useFailure>;
