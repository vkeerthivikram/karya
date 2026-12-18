export const values = (e) => Object.fromEntries(new FormData(e.currentTarget));
export const priorities = ["High", "Medium", "Low"];
export const workflowStages = (custom: string[] = []) => [
  "To do",
  "In progress",
  ...custom,
  "Done",
];
export const stages = workflowStages();

export const opts = (labels: string[]) =>
  labels.map((label) => <option key={label}>{label}</option>);

export const people = (members: { id: number; name: string }[]) =>
  members.map(({ id, name }) => (
    <option key={id} value={id}>
      {name}
    </option>
  ));
