import { useEffect, useRef, useState } from "react";
import { SelectField } from "./Field";
import { ROLES, ROLE_ABILITIES, ROLE_LABELS, type Role } from "../lib/roles";

interface RoleFieldProps {
  roles?: readonly Role[];
  defaultRole: Role;
  error?: unknown;
}

/** The "role" field of a form. It says what the chosen role can do. */
export function RoleField({ roles = ROLES, defaultRole, error }: RoleFieldProps) {
  const [role, setRole] = useState(defaultRole);
  const marker = useRef<HTMLDivElement>(null);
  // Resetting the form changes the list without a change event.
  useEffect(() => {
    const form = marker.current?.closest("form");
    const reset = () => setRole(defaultRole);
    form?.addEventListener("reset", reset);
    return () => form?.removeEventListener("reset", reset);
  }, [defaultRole]);
  return (
    <div ref={marker}>
      <SelectField
        label="Role"
        name="role"
        defaultValue={defaultRole}
        onChange={(event) => setRole(event.target.value as Role)}
        hint={ROLE_ABILITIES[role]}
        error={error}
      >
        {roles.map((item) => (
          <option key={item} value={item}>
            {ROLE_LABELS[item]}
          </option>
        ))}
      </SelectField>
    </div>
  );
}

/** Every role side by side, to compare them before choosing. */
export function RoleGuide({ roles = ROLES }: { roles?: readonly Role[] }) {
  return (
    <details className="role-guide">
      <summary>What each role can do</summary>
      <dl>
        {roles.map((role) => (
          <div key={role}>
            <dt>{ROLE_LABELS[role]}</dt>
            <dd>{ROLE_ABILITIES[role]}</dd>
          </div>
        ))}
      </dl>
    </details>
  );
}
