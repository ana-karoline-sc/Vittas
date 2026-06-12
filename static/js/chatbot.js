class MedicalScheduler {
    async sendMessage(mensagem) {
        const response = await fetch('/api/chat', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ mensagem })
        })

        const data = await response.json()

        if (!response.ok) {
            throw new Error(data.resposta || 'Não foi possível conversar com a Vitta IA.')
        }

        return data
    }
}

class ConversationalMedicalAI {
    constructor() {
        this.scheduler = new MedicalScheduler()
        this.form = document.getElementById('chatForm')
        this.input = document.getElementById('chatInput')
        this.messages = document.getElementById('chatMessages')
        this.quickReplies = document.getElementById('quickReplies')
        this.typingElement = null
    }

    init() {
        if (!this.form || !this.input || !this.messages) {
            return
        }

        this.form.addEventListener('submit', (event) => {
            event.preventDefault()
            this.handleMessage(this.input.value)
        })

        this.quickReplies?.addEventListener('click', (event) => {
            const button = event.target.closest('.quick-reply')
            if (!button) return
            this.handleMessage(button.textContent.trim())
        })
    }

    appendMessage(content, sender = 'bot') {
        const row = document.createElement('div')
        row.className = `chat-row ${sender}`

        const avatar = document.createElement('div')
        avatar.className = 'chat-avatar'
        avatar.textContent = sender === 'bot' ? 'IA' : 'Você'

        const bubble = document.createElement('div')
        bubble.className = 'chat-bubble'
        bubble.textContent = content

        if (sender === 'user') {
            row.appendChild(bubble)
            row.appendChild(avatar)
        } else {
            row.appendChild(avatar)
            row.appendChild(bubble)
        }

        this.messages.appendChild(row)
        this.messages.scrollTop = this.messages.scrollHeight
    }

    showTyping() {
        this.removeTyping()

        const row = document.createElement('div')
        row.className = 'chat-row bot'
        row.id = 'typingIndicator'

        row.innerHTML = `
            <div class="chat-avatar">IA</div>
            <div class="chat-bubble">
                <span class="typing-indicator">
                    <span></span>
                    <span></span>
                    <span></span>
                </span>
            </div>
        `

        this.typingElement = row
        this.messages.appendChild(row)
        this.messages.scrollTop = this.messages.scrollHeight
    }

    removeTyping() {
        if (this.typingElement) {
            this.typingElement.remove()
            this.typingElement = null
        }
    }

    async handleMessage(rawMessage) {
        const mensagem = rawMessage.trim()
        if (!mensagem) return

        this.appendMessage(mensagem, 'user')
        this.input.value = ''
        this.showTyping()

        try {
            const data = await this.scheduler.sendMessage(mensagem)
            this.removeTyping()
            this.appendMessage(data.resposta, 'bot')
            window.refreshDashboardData?.()
            window.loadAppointments?.()
        } catch (error) {
            this.removeTyping()
            this.appendMessage(error.message, 'bot')
        }
    }
}

window.addEventListener('DOMContentLoaded', () => {
    const ai = new ConversationalMedicalAI()
    ai.init()
    window.vittaAI = ai
})
