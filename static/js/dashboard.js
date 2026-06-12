let chartEspecialidades
let chartMeses

function destroyChart(instance) {
    if (instance) instance.destroy()
}

function normalizeChartDataset(chartData = {}) {
    return {
        labels: Array.isArray(chartData.labels) ? chartData.labels : [],
        values: Array.isArray(chartData.values) ? chartData.values : []
    }
}

function renderDashboardCharts(data) {
    const especialidadesCtx = document.getElementById('chartEspecialidades')
    const mesesCtx = document.getElementById('chartMeses')

    if (!especialidadesCtx || !mesesCtx || typeof Chart === 'undefined') {
        return
    }

    destroyChart(chartEspecialidades)
    destroyChart(chartMeses)

    const especialidades = normalizeChartDataset(data?.charts?.especialidades)
    const meses = normalizeChartDataset(data?.charts?.meses)

    chartEspecialidades = new Chart(especialidadesCtx, {
        type: 'doughnut',
        data: {
            labels: especialidades.labels,
            datasets: [{
                data: especialidades.values,
                backgroundColor: ['#7ED957', '#A8E6A3', '#FFD95A', '#8FA87D', '#5F7C50', '#DDE6C5'],
                borderWidth: 0
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            animation: false,
            plugins: {
                legend: { position: 'bottom' }
            }
        }
    })

    chartMeses = new Chart(mesesCtx, {
        type: 'bar',
        data: {
            labels: meses.labels,
            datasets: [{
                label: 'Consultas',
                data: meses.values,
                borderRadius: 12,
                backgroundColor: '#7ED957'
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            animation: false,
            plugins: {
                legend: { display: false }
            },
            scales: {
                y: {
                    beginAtZero: true,
                    ticks: {
                        precision: 0
                    }
                }
            }
        }
    })
}

async function refreshDashboardData() {
    const agendadas = document.getElementById('cardAgendadas')
    const concluidas = document.getElementById('cardConcluidas')
    const canceladas = document.getElementById('cardCanceladas')
    const proxima = document.getElementById('cardProxima')
    const detalhe = document.getElementById('cardProximaDetalhe')

    if (!agendadas || !concluidas || !canceladas || !proxima || !detalhe) {
        return
    }

    try {
        const response = await fetch('/api/dashboard')
        const data = await response.json()

        agendadas.textContent = data.cards.agendadas
        concluidas.textContent = data.cards.concluidas
        canceladas.textContent = data.cards.canceladas

        if (data.cards.proxima_consulta) {
            proxima.textContent = `${data.cards.proxima_consulta.data_br} • ${data.cards.proxima_consulta.horario}`
            detalhe.textContent = `${data.cards.proxima_consulta.especialidade} com ${data.cards.proxima_consulta.medico}`
        } else {
            proxima.textContent = 'Nenhuma'
            detalhe.textContent = 'Agende sua próxima visita'
        }

        renderDashboardCharts(data)
    } catch (error) {
        console.error('Erro ao carregar dashboard:', error)
    }
}

window.refreshDashboardData = refreshDashboardData

window.addEventListener('DOMContentLoaded', refreshDashboardData)
