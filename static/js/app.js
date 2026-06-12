const formConsulta = document.getElementById('formConsulta')
const especialidadeSelect = document.getElementById('especialidadeSelect')
const unidadeSelect = document.getElementById('unidadeSelect')
const dataConsulta = document.getElementById('dataConsulta')
const horarioSelect = document.getElementById('horarioSelect')
const consultaMensagem = document.getElementById('consultaMensagem')
const listaConsultas = document.getElementById('listaConsultas')

function setConsultaMessage(message = '', type = '') {
    if (!consultaMensagem) return
    consultaMensagem.textContent = message
    consultaMensagem.className = `inline-message ${type}`.trim()
}

function formatStatusClass(statusLabel) {
    return `status-${statusLabel.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/\s+/g, '-')}`
}

function buildOption(value, label) {
    const option = document.createElement('option')
    option.value = value
    option.textContent = label
    return option
}

async function loadAvailableSlots(selectedValue = '') {
    if (!especialidadeSelect?.value || !unidadeSelect?.value || !dataConsulta?.value || !horarioSelect) {
        return
    }

    horarioSelect.innerHTML = ''
    horarioSelect.appendChild(buildOption('', 'Carregando horários...'))

    try {
        const params = new URLSearchParams({
            especialidade: especialidadeSelect.value,
            unidade: unidadeSelect.value,
            data: dataConsulta.value
        })

        const response = await fetch(`/api/horarios-disponiveis?${params.toString()}`)
        const data = await response.json()

        horarioSelect.innerHTML = ''
        horarioSelect.appendChild(buildOption('', data.horarios.length ? 'Selecione...' : 'Sem horários disponíveis'))

        data.horarios.forEach((horario) => {
            const option = buildOption(horario, horario)
            if (horario === selectedValue) option.selected = true
            horarioSelect.appendChild(option)
        })
    } catch (error) {
        horarioSelect.innerHTML = ''
        horarioSelect.appendChild(buildOption('', 'Erro ao carregar horários'))
    }
}

async function createAppointment(payload) {
    const response = await fetch('/api/consultas', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
    })

    return response.json().then((data) => ({ ok: response.ok, data }))
}

function renderAppointments(items) {
    if (!listaConsultas) return

    if (!items.length) {
        listaConsultas.innerHTML = '<div class="empty-state">Você ainda não possui consultas registradas.</div>'
        return
    }

    listaConsultas.innerHTML = items.map((consulta) => `
        <article class="history-item">
            <div class="history-main">
                <strong>${consulta.especialidade}</strong>
                <span>${consulta.medico} • ${consulta.unidade}</span>
            </div>
            <div class="history-meta">
                <strong>${consulta.data_br} às ${consulta.horario}</strong>
                <span class="status-badge ${formatStatusClass(consulta.status_label)}">${consulta.status_label}</span>
            </div>
            <div class="history-actions">
                ${['Agendada', 'Reagendada'].includes(consulta.status_label) ? `
                    <button class="mini-button" data-action="reagendar" data-id="${consulta.id}" data-especialidade="${consulta.especialidade}" data-unidade="${consulta.unidade}">Reagendar</button>
                    <button class="mini-button" data-action="cancelar" data-id="${consulta.id}">Cancelar</button>
                ` : ''}
            </div>
        </article>
    `).join('')
}

async function loadAppointments() {
    if (!listaConsultas) return

    try {
        const response = await fetch('/api/consultas')
        const data = await response.json()
        renderAppointments(data)
    } catch (error) {
        listaConsultas.innerHTML = '<div class="empty-state">Não foi possível carregar suas consultas.</div>'
    }
}

async function handleScheduleSubmit(event) {
    event.preventDefault()

    const payload = {
        especialidade: especialidadeSelect.value,
        unidade: unidadeSelect.value,
        data: dataConsulta.value,
        horario: horarioSelect.value
    }

    const result = await createAppointment(payload)
    setConsultaMessage(result.data.mensagem, result.ok ? 'success' : 'error')

    if (result.ok) {
        formConsulta.reset()
        horarioSelect.innerHTML = ''
        horarioSelect.appendChild(buildOption('', 'Selecione...'))
        await loadAppointments()
        window.refreshDashboardData?.()
    }
}

async function handleCancel(id) {
    const response = await fetch(`/api/consultas/${id}/cancelar`, { method: 'POST' })
    const data = await response.json()
    setConsultaMessage(data.mensagem, response.ok ? 'success' : 'error')
    await loadAppointments()
    window.refreshDashboardData?.()
}

async function handleReschedule(button) {
    const consultaId = button.dataset.id
    const especialidade = button.dataset.especialidade
    const unidade = button.dataset.unidade

    const novaData = window.prompt('Digite a nova data no formato AAAA-MM-DD:')
    if (!novaData) return

    const params = new URLSearchParams({
        especialidade,
        unidade,
        data: novaData
    })

    const horariosResponse = await fetch(`/api/horarios-disponiveis?${params.toString()}`)
    const horariosData = await horariosResponse.json()

    if (!horariosData.horarios?.length) {
        setConsultaMessage('Não há horários livres nessa data para reagendamento.', 'error')
        return
    }

    const novoHorario = window.prompt(`Escolha um horário disponível:\n${horariosData.horarios.join(', ')}`)
    if (!novoHorario) return

    const response = await fetch(`/api/consultas/${consultaId}/reagendar`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            especialidade,
            unidade,
            data: novaData,
            horario: novoHorario
        })
    })

    const data = await response.json()
    setConsultaMessage(data.mensagem, response.ok ? 'success' : 'error')
    await loadAppointments()
    window.refreshDashboardData?.()
}

document.addEventListener('click', (event) => {
    const button = event.target.closest('[data-action]')
    if (!button) return

    const action = button.dataset.action
    if (action === 'cancelar') {
        handleCancel(button.dataset.id)
    }

    if (action === 'reagendar') {
        handleReschedule(button)
    }
})

;[especialidadeSelect, unidadeSelect, dataConsulta].forEach((field) => {
    field?.addEventListener('change', () => loadAvailableSlots())
})

formConsulta?.addEventListener('submit', handleScheduleSubmit)

window.loadAppointments = loadAppointments

window.addEventListener('DOMContentLoaded', () => {
    if (horarioSelect) {
        horarioSelect.innerHTML = ''
        horarioSelect.appendChild(buildOption('', 'Selecione...'))
    }

    loadAppointments()
})
