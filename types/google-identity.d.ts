// The small part of Google Identity Services (https://accounts.google.com/gsi/client) the app uses.
declare namespace google.accounts.id {
  interface CredentialResponse {
    credential: string;
  }
  function initialize(config: {
    client_id: string;
    callback: (response: CredentialResponse) => void;
    auto_select?: boolean;
    cancel_on_tap_outside?: boolean;
    context?: string;
    ux_mode?: string;
  }): void;
  function renderButton(parent: HTMLElement, options: Record<string, string | number>): void;
  function disableAutoSelect(): void;
}

interface Window {
  google?: typeof google;
}
