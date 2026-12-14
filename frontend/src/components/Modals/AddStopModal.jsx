import { useState } from 'react';

// AddStopModal - Modal for adding a new delivery stop by place name
export default function AddStopModal({ isOpen, onClose, onSubmit }) {
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  if (!isOpen) return null;

  const handleSubmit = async (e) => {
    e.preventDefault();
    const form = e.target;
    const placeName = form.newStopName.value.trim();
    const payload = {
      name: placeName,
      place_name: placeName,
      demand: parseFloat(form.newStopDemand.value),
      priority: form.newStopPriority.value,
      tw_start: parseFloat(form.newStopTwStart.value),
      tw_end: parseFloat(form.newStopTwEnd.value),
    };
    setError('');
    setSaving(true);
    try {
      const errMsg = await onSubmit(payload, form);
      if (errMsg) {
        setError(errMsg);
      }
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="modal-overlay" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal-card">
        <div className="modal-header">
          <h3><i className="fa-solid fa-plus-circle"></i> Add Delivery Stop</h3>
          <button className="btn-close" onClick={onClose}>&times;</button>
        </div>
        <form onSubmit={handleSubmit}>
          <div className="modal-body">
            <div className="form-group">
              <label>Place Name</label>
              <input
                type="text"
                name="newStopName"
                className="input-control"
                placeholder="e.g. Kottayam, Kerala or Thiruvalla"
                required
              />
              <small style={{ color: 'var(--text-muted)', fontSize: '0.75rem', marginTop: '4px', display: 'block' }}>
                Coordinates are automatically resolved from the place name.
              </small>
            </div>
            {error && (
              <div style={{ color: 'var(--danger)', fontSize: '0.82rem', marginBottom: '10px' }}>
                <i className="fa-solid fa-circle-exclamation"></i> {error}
              </div>
            )}
            <div className="form-row">
              <div className="form-group">
                <label>Demand Weight (kg)</label>
                <input
                  type="number"
                  name="newStopDemand"
                  className="input-control"
                  defaultValue="25"
                  min="1"
                  required
                />
              </div>
              <div className="form-group">
                <label>Priority</label>
                <select name="newStopPriority" className="input-control" defaultValue="NORMAL">
                  <option value="CRITICAL">Critical (Life-saving/Urgent)</option>
                  <option value="HIGH">High (Perishables)</option>
                  <option value="NORMAL">Normal</option>
                  <option value="LOW">Low</option>
                </select>
              </div>
            </div>
            <div className="form-row">
              <div className="form-group">
                <label>Window Start (min)</label>
                <input
                  type="number"
                  name="newStopTwStart"
                  className="input-control"
                  defaultValue="30"
                  min="0"
                  required
                />
              </div>
              <div className="form-group">
                <label>Window End (min)</label>
                <input
                  type="number"
                  name="newStopTwEnd"
                  className="input-control"
                  defaultValue="180"
                  min="1"
                  required
                />
              </div>
            </div>
          </div>
          <div className="modal-footer">
            <button type="button" className="btn btn-secondary" onClick={onClose} disabled={saving}>
              Cancel
            </button>
            <button type="submit" className="btn btn-primary" disabled={saving}>
              {saving ? 'Locating & Saving...' : 'Save Stop'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
