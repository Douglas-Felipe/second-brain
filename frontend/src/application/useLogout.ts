import { logout } from "../infrastructure/diaryApi";
import type { Failure } from "./useFailure";

export function useLogout(failure: Failure, onSessionEnd: () => void) {
  return async () => {
    try {
      await logout();
      onSessionEnd();
    } catch (error) {
      failure.fail(error);
    }
  };
}
