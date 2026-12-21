export function FormInput({
  value,
  onChange,
  placeholder,
  type = "text",
}: {
  value: string;
  onChange: (v: string) => void;
  placeholder?: string;
  type?: string;
}) {
  return (
    <input
      type={type}
      value={value}
      onChange={e => onChange(e.target.value)}
      placeholder={placeholder}
      style={{
        width: "100%",
        padding: "10px 14px",
        borderRadius: 8,
        border: "1px solid var(--border)",
        background: "var(--surface-alt)",
        color: "var(--text-1)",
        fontSize: 14,
        fontFamily: "'Plus Jakarta Sans',system-ui,sans-serif",
        outline: "none",
      }}
    />
  );
}
