// Shared JSDoc types for the API payloads and client state. Type-only: nothing runs here.

/**
 * A DOM element built by h() or found by $(). Typed as the union of the element kinds the app
 * uses, so form controls, dialogs and forms can be used without casts at every call site.
 * @typedef {HTMLElement & HTMLInputElement & HTMLDialogElement & HTMLFormElement} El
 *
 * A DOM event from a form control the app built: target and currentTarget are typed as El.
 * @typedef {Event & { target: El, currentTarget: El }} UiEvent
 *
 * @typedef {"lost" | "found"} Kind
 * @typedef {"open" | "matched" | "resolved"} ReportStatus
 *
 * @typedef {object} Attributes
 * @property {string} category
 * @property {string} title
 * @property {string} color
 * @property {string} brand
 * @property {string[]} features
 * @property {string[]} keywords
 *
 * @typedef {object} Report public view of a report (never includes private details)
 * @property {string} id
 * @property {Kind} kind
 * @property {string} description
 * @property {string} zone
 * @property {string} location_detail
 * @property {string} occurred_at
 * @property {string} created_at
 * @property {ReportStatus} status
 * @property {Attributes} attributes
 * @property {boolean} has_image
 *
 * @typedef {object} DetectiveNote
 * @property {"same" | "possibly_same" | "different"} verdict
 * @property {number} confidence
 * @property {string} rationale
 *
 * @typedef {object} Match
 * @property {string} id
 * @property {number} score
 * @property {Record<string, number | null>} breakdown
 * @property {string[]} reasons
 * @property {DetectiveNote | null} detective
 * @property {"proposed" | "verifying" | "verified" | "locked" | "returned"} status
 * @property {number} attempts_left
 * @property {Report} counterpart
 * @property {string | null} [pickup_code]
 * @property {string | null} [handover_location]
 *
 * @typedef {object} AgentEvent
 * @property {string} agent
 * @property {string} action
 * @property {string} detail
 * @property {number | null} [duration_ms]
 * @property {string} at
 *
 * @typedef {object} CaseData owner view of a report
 * @property {Report} report
 * @property {string} contact_name
 * @property {Match[]} matches
 * @property {{ id: string, message: string, created_at: string }[]} notifications
 * @property {AgentEvent[]} trace
 *
 * @typedef {object} Meta
 * @property {string[]} zones
 * @property {string[]} categories
 * @property {boolean} ai_enabled
 * @property {string} [google_client_id]
 * @property {boolean} [sign_in_required]
 *
 * @typedef {object} Session signed-in Google user, kept in sessionStorage
 * @property {string} token
 * @property {string} name
 * @property {string} email
 * @property {string} picture
 * @property {number} exp
 *
 * @typedef {object} College
 * @property {string} id
 * @property {string} name
 * @property {string} code
 *
 * @typedef {object} Me
 * @property {string} email
 * @property {string} name
 * @property {College | null} college
 * @property {string | null} role
 * @property {boolean} super_admin
 *
 * @typedef {object} SavedCase a case filed from this browser
 * @property {string} id
 * @property {string} token
 * @property {string} kind
 * @property {string} title
 * @property {string} created
 *
 * @typedef {object} ZoneActivity
 * @property {string} name
 * @property {number} x
 * @property {number} y
 * @property {number} lost
 * @property {number} found
 *
 * @typedef {object} Campus the WebGL campus scene (static/campus3d.js, lazy-loaded)
 * @property {(zones: ZoneActivity[]) => void} update
 * @property {(name: string) => void} setActive
 * @property {() => void} destroy
 *
 * @typedef {object} CampusModule
 * @property {(container: HTMLElement, options: { roads: string[][], onSelect: (name: string) => void }) => Campus} createCampus
 *
 * @typedef {object} Draft a report being filled in
 * @property {Kind} kind
 * @property {string} description
 * @property {string} zone
 * @property {string} when
 * @property {string} spot
 * @property {string} name
 * @property {string} secret
 * @property {File | null} file
 *
 * @typedef {object} AdminRow one row of the admin listing
 * @property {Report} report
 * @property {string} college
 * @property {string} reported_by
 * @property {string} email
 * @property {number} matches
 *
 * @typedef {object} AppState
 * @property {Meta} meta
 * @property {Report[]} items
 * @property {{ q: string, category: string, zone: string, sort: string }} filters
 * @property {any} insights
 * @property {ReturnType<typeof setInterval> | null} poll
 * @property {{ m: Match, id: string, saved: SavedCase, questions: string[] } | null} claim the claim being answered
 * @property {string} [lastSnapshot] fingerprint of the case on screen, to spot server-side changes
 * @property {Session | null} [user]
 * @property {Me | null} [me]
 * @property {Campus | null} [campus]
 * @property {{ college_id: string, kind: string, status: string, q: string }} [adminFilters]
 */

export {};
