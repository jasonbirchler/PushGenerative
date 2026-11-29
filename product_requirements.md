# Push Generative

## Overview
The goal of this product is to create an 8 track MIDI sequencer focused on generative music. Each track is associated with either a known MIDI device or a generic device that the app creates for routing to the desired destination outside of the app. The Push 2 is used as the control surface for the app.

- 8 Devices
    - each assignable to one hardware MIDI device
    - each has one of the following sequencer types
        - arp
        - euclidian
        - l-system
        - vector
        - turing machine
    - device mappings
        - can be applied for CC control via encoders
        - mappings supplied by [Pencil Research MIDI repo](https://github.com/pencilresearch/midi)
- Project
    - persistent
    - determines tempo, scale, root

## UI Patterns

### Display

- divided into 3 sections
    - header
        - info bar
            - divided into 8 sections aligned with the encoders/buttons
            - each section displays the value of a parameter and its label depending on context
            - the value is a rectangular box 20px high
            - the label is 12px text below the value box
            - the text and outline of value boxes are the same color
            - the fill lighter hue of the same color
            - fill reflects the actual value (most often it will represent a MIDI value between 0 and 127)
    - main
        - space not used by header and footer
        - 3 sections; each 1/3 display width
            - left
                - 4 lines of text
                - contextual information
                - default info
                    - project tempo
                    - project root note
                    - project scale
                    - project name
            - center
                - page title
            - right
                - visual representation of the notes being generated and sent to the selected device, scrolling in real time
                - does not need to be precise, but needs to give the use a good sense of what is happening
    - footer
        - divided into 8 sections aligned with the encoders/buttons
        - each section represents one of the 8 possible MIDI devices
        - each section will contain a box which will be formatted similar to the value boxes in the header section, with the following exceptions
           - the color of each box will be an arbitrary color chosen by the user when the device is assigned
           - the label will be the name of the device in the main color - same as box outline - positioned centered inside the box
           - the fill acts like a live VU meter to indicate whether notes are being sent to a device, and it will be a lighter hue of the main color
        - in the default state, when no device is assigned, the box will be empty
- Display is paged
    - A page is generally 8 parameters; each mapped to the corresponding encoder and top row button
    - when there are more than 8 parameters, the parameters are divided into pages of 8
    - navigating pages is done with the BUTTON_PAGE_LEFT and BUTTON_PAGE_RIGHT buttons, or the master encoder

### Buttons

- logical button groups
    - top row
        - BUTTON_UPPER_ROW_1
        - BUTTON_UPPER_ROW_2
        - BUTTON_UPPER_ROW_3
        - BUTTON_UPPER_ROW_4
        - BUTTON_UPPER_ROW_5
        - BUTTON_UPPER_ROW_6
        - BUTTON_UPPER_ROW_7
    - bottom row
        - BUTTON_UPPER_ROW_8
        - BUTTON_LOWER_ROW_1
        - BUTTON_LOWER_ROW_2
        - BUTTON_LOWER_ROW_3
        - BUTTON_LOWER_ROW_4
        - BUTTON_LOWER_ROW_5
        - BUTTON_LOWER_ROW_6
        - BUTTON_LOWER_ROW_7
        - BUTTON_LOWER_ROW_8
    - left side
        - BUTTON_TAP_TEMPO
        - BUTTON_METRONOME
        - BUTTON_DELETE
        - BUTTON_UNDO
        - BUTTON_MUTE
        - BUTTON_SOLO
        - BUTTON_STOP
        - BUTTON_CONVERT
        - BUTTON_DOUBLE_LOOP
        - BUTTON_QUANTIZE
        - BUTTON_DUPLICATE
        - BUTTON_NEW
        - BUTTON_FIXED_LENGTH
        - BUTTON_AUTOMATE
        - BUTTON_RECORD
        - BUTTON_PLAY
    - right side
        - BUTTON_1_32T
        - BUTTON_1_32
        - BUTTON_1_16T
        - BUTTON_1_16
        - BUTTON_1_8T
        - BUTTON_1_8
        - BUTTON_1_4T
        - BUTTON_1_4
        - BUTTON_SETUP
        - BUTTON_USER
        - BUTTON_ADD_DEVICE
        - BUTTON_ADD_TRACK
        - BUTTON_DEVICE
        - BUTTON_MIX
        - BUTTON_BROWSE
        - BUTTON_CLIP
        - BUTTON_MASTER
        - BUTTON_UP
        - BUTTON_DOWN
        - BUTTON_LEFT
        - BUTTON_RIGHT
        - BUTTON_REPEAT
        - BUTTON_ACCENT
        - BUTTON_SCALE
        - BUTTON_LAYOUT
        - BUTTON_NOTE
        - BUTTON_SESSION
        - BUTTON_OCTAVE_UP
        - BUTTON_OCTAVE_DOWN
        - BUTTON_PAGE_LEFT
        - BUTTON_PAGE_RIGHT
        - BUTTON_SHIFT
        - BUTTON_SELECT
- colors
    - colors represent state
    - if a button's action is available, it should be lit
    - B&W button states
        - off (black)
        - available (light_gray)
        - active (white)
    - color button states
        - off (black)
        - available (light_gray)
        - active (color)
            - depends on context
            - play = green
            - record = red
            - mute = blue
            - solo = yellow
            - lower row reflect track color
            - other RGB buttons TBD
- animation
    - context dependant
    - push2-python defines all the animation states

### Pads

- pad color will be contextual
- pad state
    - off (black)
    - other states are based on contextual color
        - pressed = brightest
        - active = medium
        - available = dim

### Encoders

- tempo encoder used for setting project tempo
- swing encoder used for setting swing per clip
- master encoder
    - used for pagination when available
    - in mixer view, used to adjust master volume
        - since no audio is being generated, this sends MIDI CC7 to all MIDI devices

### Touchstrip

behavior TBD

## Functionality

### Global

certain functionality will be the same or similar globally. this includes:

- pressing one of the lower row buttons sets the active device in the current context
- rotating ENCODER_MASTER will paginate options in the display header in all views except Mix
- BUTTON_SHIFT will toggle the shift state
    - shift state will change the behavior of buttons and encoders based on context
- BUTTON_PLAY will start/stop the sequencer
- ENCODER_TEMPO will adjust the tempo of the project
    - 1BPM increments
    - 0.1BPM increments when shift is pressed
- BUTTON_TAP_TEMPO will allow the user to manually tap the tempo

### Modes

there are 2 primary modes. these are the core states that the sequencer can be in. modes include a specific combination of display rendering, pad and button behavior, and encoder behavior

- Session Mode
    - activated via BUTTON_SESSION
    - this is essentially the performance screen
    - the column of pads below each lower row button will hold Clips
        - a Clip is all of the parameters defined by the user which when played output MIDI events
        - only one Clip can be active at a time
        - starting a Clip will stop the currently active Clip on the next loop boundary
            - e.g. if a 4 bar Clip is playing and the user starts another Clip for the same device during the second bar, the new Clip will start after the 4 bar Clip has finished its current iteration
        - pressing one of the "quantize" buttons (listed below) triggers all Clips in the same row to start on the next loop boundary
            - BUTTON_1_32T
            - BUTTON_1_32
            - BUTTON_1_16T
            - BUTTON_1_16
            - BUTTON_1_8T
            - BUTTON_1_8
            - BUTTON_1_4T
            - BUTTON_1_4
        - Clip parameters are defined in Note Mode
        - If there are more than 8 Clips assigned to a device, BUTTON_UP and BUTTON_DOWN will be used to scroll through the Clips
- Note Mode
    - activated via BUTTON_NOTE
    - this is for defining Clips and the notes they contain
    - encoders are used to adjust the parameters of the currently active Clip
    - non-sequencer-baser parameters:
        - swing
        - length
    - behavior of pads is determined by the type of sequencer assigned to the Clip

### Views

views are primarily displaying rendering for specific purposes. they also define encoder behavior as well as upper and lower row button behavior.

- Mixer View
    - activated via BUTTON_MIX
        - acts as either a toggle or temporary hold
        - single press of BUTTON_MIX will toggle the view
        - long press of BUTTON_MIX will hold the view until released
    - this is for adjusting the volume of each device
    - it will render a small vertical fader for each device in the main section of the display
    - the encoder associated with each device will adjust the volume of that device
    - the master encoder will adjust the master volume
- Clip View
    - activated via BUTTON_CLIP
        - acts as either a toggle or temporary hold
        - single press of BUTTON_CLIP will toggle the view
        - long press of BUTTON_CLIP will hold the view until released
    - this is for adjusting the parameters of the currently active Clip
    - Clip parameters are determined by its sequencer type
    - parameters are displayed in the header section of the display
    - the encoder associated with each parameter will adjust that parameter
- Device View
    - activated via BUTTON_DEVICE
        - acts as either a toggle or temporary hold
        - single press of BUTTON_DEVICE will toggle the view
        - long press of BUTTON_DEVICE will hold the view until released
        - if there are no devices in the project this button will activate the Add Device View
    - this is for adjusting the parameters of the currently active device
    - parameters are displayed in the header section of the display
    - the encoder associated with each parameter will adjust that parameter
- Add Device View
    - activated via BUTTON_ADD_DEVICE
    - this is for adding a new device to the project
    - only active if the project has fewer than 8 devices
    - the display will show a list of available MIDI devices
    - the user can scroll through the list of devices using the encoder associated with the device
- Setup View
    - activated via BUTTON_SETUP
    - this is for adjusting the project settings
    - parameters are displayed in the header section of the display
    - the encoder associated with each parameter will adjust that parameter
    - options:
        - on start open last project or blank project
- Scale View
    - activated via BUTTON_SCALE
    - this is for adjusting the scale and root note of the project
    - displays a list of musical scales from which the user can choose in main area
    - the chosen root/scale will lock notes of all clips to the chosen scale
    - parameters are displayed in the header section of the display
    - ENCODER_1 used to change root note
    - ENCODER_2 used to select scale

### Sequencers
the sequencer that is assigned to a clip determines the behavior of the pads in the main section of the display, as well as the parameters that are displayed in the header section of the display while in Clip View. Sequencer types have the following behaviors/characteristics:

#### Arp

- pads are used to select notes
- all 64 pads are used to select notes
- all notes in the scale are illuminated in white
- the root note (determined by the project settings) is illuminated in the track color
- parameters:
    - arp direction
        - up
        - down
        - up/down
    - arp octave
        - [1,2,3,4]
    - arp rate
        - [1/16, 1/8, 1/4, 1/2, 1, 2, 4, 8]

#### Euclidian

- pads are used to select notes
- all 64 pads are used to select notes
- all notes in the scale are illuminated in white
- the root note (determined by the project settings) is illuminated in the track color
- parameters:
    - type
    - lead
        - a monophonic sequence
    - rhythm
        - polyphonic/polyrhythmic, focused on creating separate patterns for the purpose of sequencing drums
        - user can select:
            - up to 8 drums (effectively 8 euclidean patterns)
            - note and/or channel for each pattern (some MIDI devices map drums to notes on the same channel, others to different channels)
    - euclidian pattern
        - for lead type there is one pattern, for rhythm there is one per drum
        - [1,2,3,4,5,6,7,8,9]
    - euclidian rate
        - [1/16, 1/8, 1/4, 1/2, 1, 2, 4, 8]

#### L-System
is a port of [flora](https://github.com/jaseknighter/flora)

#### Vector
vector sequencer is a port of [VictorVector](https://github.com/jasonbirchler/victor_vector). The pads on the MIDI grid used in VictorVector should map cleanly to the pads on the Push 2.

#### Turing Machine
a port of the [Music Thing Modular Turing Machine](https://www.musicthing.co.uk/Turing-Machine/). one important distinction is that all note output should be locked to the scale of the project, whereas the original Turing Machine simply outputs CV.

## Data Structures

### Settings
settings are global to the application and are stored in a file. there is one settings file.

### Project
one project is active at a time. a project is stored to a file and it has:

- a tempo
- a scale
- a root note
- up to 8 Devices

### Device
a device has:

- a name
- a MIDI device
- 0 or more clips


### Clip
a clip has:

- a sequencer
- a grid location (col,row)
    - there can only be 8 columns (1 per device)
    - there can be 0 or more rows

### Sequencer
a sequencer has:

- a type
    - arp
    - euclidian
    - l-system
    - vector
- a list of parameters

## Workflow

- user selects a project
    - settings determine whether to open the last project or a blank project
    - if no projects exist, a blank project is created
- user adds devices to the project
- user adds clips to devices
    - when in Note mode, pressing BUTTON_NEW adds a clip to the currently selected device in the next available row (e.g. if col1 row6 is the last clip, then a new clip will be added to col1 row7)
    - user assigns a seqeuncer type to the clip
    - user 
- user adjusts parameters of clips

## Coding Style

- use `snake_case` for variables and functions
- use `PascalCase` for classes
- use `SCREAMING_SNAKE_CASE` for constants
- make sure all color values, parameter values, etc. are consolidated for ease of editing
