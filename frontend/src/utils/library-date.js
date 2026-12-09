const formatter = new Intl.DateTimeFormat('zh-CN', {
  dateStyle: 'medium', timeStyle: 'medium'
});

export function formatLibraryDate(value) {
  const date = new Date(value);
  return value && Number.isFinite(date.getTime()) ? formatter.format(date) : '日期未知';
}
