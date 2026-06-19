import os

filepath = "collectors/miaoxiang_client.py"
with open(filepath, "r", encoding="utf-8") as f:
    lines = f.readlines()

new_lines = []
in_simulated_data = False

for i, line in enumerate(lines):
    if "def _get_simulated_data(" in line:
        in_simulated_data = True
        new_lines.append('    def _get_simulated_data(self, endpoint: str, payload: dict) -> dict:\n')
        new_lines.append('        """Removed in favor of strictly using real API data."""\n')
        new_lines.append('        raise RuntimeError(f"Simulated data is strictly forbidden. Real API request to {endpoint} failed.")\n')
        continue
        
    if in_simulated_data:
        # Stop skipping lines when we reach the next function definition (`def _post`)
        if line.strip().startswith("def _post("):
            in_simulated_data = False
            new_lines.append(line)
        continue
        
    new_lines.append(line)

with open(filepath, "w", encoding="utf-8") as f:
    f.writelines(new_lines)
print("Cleaned up miaoxiang_client.py")
