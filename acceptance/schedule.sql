SELECT t.name AS technician,v.day,v.hour,c.name AS customer,v.status
FROM final_schedule v JOIN technicians t ON t.id=v.tech JOIN customers c ON c.id=v.customer
WHERE v.day=service_day() ORDER BY t.id,v.hour;
